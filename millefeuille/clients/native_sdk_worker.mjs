import {configuredProfile} from './native_profile.mjs';
/** Owned one-call worker. Existing supported native SDK/auth route only.
 * Local process exit/reap is NOT graceful SDK teardown or remote cancellation.
 */
import {createRequire} from 'node:module';
import {existsSync, readFileSync, realpathSync, statSync} from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {completeRequest, canonical, validateRequest, deadlinePolicy} from './sdk_science.mjs';

// Installation configuration contains a package location, never credentials or a
// private SDK entrypoint. Resolve ONLY OpenClaw's declared public export names.
const publicNames = ['runtime-config-snapshot', 'simple-completion-runtime'];
function installedOpenClaw() {
  const [major, minor] = process.versions.node.split('.').map(Number);
  if (!((major === 24 && minor >= 16) ||
        major > 26 || (major === 26 && minor >= 1))) {
    throw new Error('native-node-version-unsupported');
  }
  const local = createRequire(import.meta.url);
  let manifest = process.env.MILLEFEUILLE_OPENCLAW_PACKAGE_JSON;
  let source = 'configured';
  if (manifest !== undefined) {
    if (!path.isAbsolute(manifest) || path.basename(manifest) !== 'package.json') {
      throw new Error('native-openclaw-manifest-invalid');
    }
  } else {
    source = 'node-resolution';
    let entry;
    try {
      entry = local.resolve('openclaw/plugin-sdk/runtime-config-snapshot');
    } catch (error) {
      // Retain the already-qualified container route, never mask a broken
      // installed package/export with this compatibility location.
      if (error.code !== 'MODULE_NOT_FOUND' ||
          (local.resolve.paths('openclaw') ?? []).some(directory =>
            existsSync(path.join(directory, 'openclaw', 'package.json')))) throw error;
      source = 'qualified-app-compatibility';
      manifest = '/app/package.json';
    }
    if (entry) {
      let directory = path.dirname(realpathSync(entry));
      while (directory !== path.dirname(directory)) {
        const candidate = path.join(directory, 'package.json');
        try {
          if (JSON.parse(readFileSync(candidate, 'utf8')).name === 'openclaw') {
            manifest = candidate;
            break;
          }
        } catch (error) {
          if (error.code !== 'ENOENT') throw error;
        }
        directory = path.dirname(directory);
      }
    }
  }
  if (!manifest) throw new Error('native-openclaw-installation-required');
  manifest = realpathSync(manifest);
  const info = statSync(manifest);
  if (!info.isFile() || info.size > 1048576) throw new Error('native-openclaw-manifest-invalid');
  const pkg = JSON.parse(readFileSync(manifest, 'utf8'));
  if (pkg.name !== 'openclaw' || typeof pkg.version !== 'string' ||
      !/^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$/.test(pkg.version)) {
    throw new Error('native-openclaw-package-invalid');
  }
  const root = path.dirname(manifest);
  const host = createRequire(manifest);
  const exports = {};
  for (const name of publicNames) {
    const key = './plugin-sdk/' + name;
    if (!Object.hasOwn(pkg.exports ?? {}, key)) throw new Error('native-openclaw-public-export-required');
    const entry = realpathSync(host.resolve('openclaw/plugin-sdk/' + name));
    const relative = path.relative(root, entry);
    if (!relative || relative.startsWith('..' + path.sep) || path.isAbsolute(relative)) {
      throw new Error('native-openclaw-export-outside-package');
    }
    exports[name] = entry;
  }
  return {manifest, version:pkg.version, source, exports};
}
async function publicSdk() {
  const installation = installedOpenClaw();
  const runtime = await import(pathToFileURL(installation.exports['runtime-config-snapshot']).href);
  const completion = await import(pathToFileURL(installation.exports['simple-completion-runtime']).href);
  if (typeof runtime.getRuntimeConfig !== 'function' ||
      typeof completion.prepareSimpleCompletionModelForAgent !== 'function' ||
      typeof completion.completeWithPreparedSimpleCompletionModel !== 'function') {
    throw new Error('native-openclaw-public-functions-required');
  }
  return {installation, runtime, completion};
}
const rawWrite = process.stdout.write.bind(process.stdout);
process.stdout.write = () => true;
process.stderr.write = () => true;
const emit = value => new Promise((resolve, reject) => rawWrite(canonical(value)+String.fromCharCode(10), e => e ? reject(e) : resolve()));
const workerStarted=performance.now();
let timer = setTimeout(() => process.exit(124), 280000);
const diagnostic = {stage:'sdk-request-validation'};
let result;
try {
  const preflight = process.argv.length === 3 && process.argv[2] === '--preflight';
  if ((!preflight && process.argv.length !== 2) ||
      (!preflight && process.env.MILLEFEUILLE_EXECUTION_PROFILE !== 'native-sdk-bridge/v1')) throw new Error('profile');
  if (['NODE_OPTIONS','NODE_PATH','LD_PRELOAD','LD_AUDIT'].some(k => process.env[k])) throw new Error('startup-loader');
  if (preflight) {
    diagnostic.stage='sdk-public-import';
    const {installation} = await publicSdk();
    await emit({schema:'millefeuille-native-sdk-installation/v1',ready:true,
      node:process.versions.node,openclaw_version:installation.version,
      resolution:installation.source,public_exports:publicNames,
      authentication_checked:false,provider_called:false});
    clearTimeout(timer);
    process.exit(0);
  }
  const chunks=[];
  for await (const chunk of process.stdin) { chunks.push(chunk); }
  const wire=Buffer.concat(chunks).toString('utf8');
  const request=JSON.parse(wire);
  validateRequest(request,wire);
  const policy=deadlinePolicy(request,'native-sdk-bridge/v1');
  if(policy.category){
    clearTimeout(timer);
    timer=setTimeout(()=>process.exit(124),Math.max(1,policy.owned_node_timeout_ms-(performance.now()-workerStarted)));
  }
  const selectedProfile = configuredProfile();
  diagnostic.stage='sdk-public-import';
  const {runtime:{getRuntimeConfig}, completion} = await publicSdk();
  result=await completeRequest(request,completion,getRuntimeConfig(),selectedProfile,diagnostic,wire,null,'native-sdk-bridge/v1');
  const output=canonical(result);

  await emit(result);
  clearTimeout(timer);
  process.exit(0);
} catch (error) {
  const safe = {};
  const layers = {
    'sdk-public-import':'node-prepare',
    'sdk-request-validation':'node-request',
    'sdk-prepare-selected-oauth':'node-prepare',
    'sdk-single-science-completion':'node-result',
    'sdk-provider-result-validation':'node-result',
    'sdk-output-json-validation':'node-json',
    'sdk-usage-validation':'node-usage',
    'sdk-response-serialization':'node-serialization'
  };
  if (Object.hasOwn(layers, diagnostic.stage)) {
    safe.stage=diagnostic.stage;
    safe.layer=layers[diagnostic.stage];
  }
  for (const key of ['payload_count','response_count']) {
    if (Number.isSafeInteger(diagnostic[key]) && diagnostic[key]>=0 && diagnostic[key]<=1000000) safe[key]=diagnostic[key];
  }
  if (diagnostic.http_status===null || (Number.isInteger(diagnostic.http_status) && diagnostic.http_status>=100 && diagnostic.http_status<=599)) safe.http_status=diagnostic.http_status;
  if (typeof diagnostic.provider_request_id==='string' && /^(?:req|resp)_[A-Za-z0-9_-]{1,120}$/.test(diagnostic.provider_request_id)) safe.provider_request_id=diagnostic.provider_request_id;
  if (['stop','length','toolUse','error','aborted'].includes(diagnostic.stop_reason)) safe.stop_reason=diagnostic.stop_reason;
  if (diagnostic.usage && typeof diagnostic.usage==='object' && !Array.isArray(diagnostic.usage)) {
    const usage={};
    for (const key of ['input','output','cacheRead','cacheWrite','totalTokens']) {
      if (Number.isSafeInteger(diagnostic.usage[key]) && diagnostic.usage[key]>=0) usage[key]=diagnostic.usage[key];
    }
    if (Object.keys(usage).length) safe.usage=usage;
  }
  if(typeof diagnostic.caller_signal_aborted==='boolean')safe.caller_signal_aborted=diagnostic.caller_signal_aborted;
  if(['TimeoutError','AbortError','unknown'].includes(diagnostic.caller_signal_reason))safe.caller_signal_reason=diagnostic.caller_signal_reason;
  for(const key of ['elapsed_ms','completion_timeout_ms','caller_signal_timeout_ms','owned_node_timeout_ms','python_timeout_ms']){
    if(Number.isSafeInteger(diagnostic[key]) && diagnostic[key]>=0 && diagnostic[key]<=3600000)safe[key]=diagnostic[key];
  }
  const rd=error && typeof error==='object' ? Object.getOwnPropertyDescriptor(error,'rule') : null;
  const rule=rd && Object.hasOwn(rd,'value') ? rd.value : null;
  if (typeof rule==='string' && (/^node-gate-(00[1-9]|0[12][0-9])$/.test(rule) || ['node-request-identity','node-output-json'].includes(rule))) safe.rule=rule;
  await emit({error:'native-sdk-failed-no-retry',...safe,uncertain:true,retry:'never-automatically'});
  clearTimeout(timer);
  process.exit(1);
}
