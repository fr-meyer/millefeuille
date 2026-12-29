# CHANGELOG

<!-- version list -->

## v0.6.0 (2026-12-29)

### Research workflow

- Prepare a Notion table from reviewed CSV values, render the request, and compare two saved readbacks with the source PDF and page assignments. The exporter is offline and leaves the Notion write to the caller.
- Process multi-PDF source sets with explicit scope, ordered provenance, and recovery checks. Oversized PDF pages can use lossless OCR tiles.
- Restore the packaged CLI's disabled scientific summary default and convert Markdown tables to fenced CSV without the optional URL linkifier.

### Compatibility and operations

- Python 3.11 or later is required. The legacy Hydra interface remains available. The offline table commands do not require provider keys.
- Review source assignments before publication. Live OCR, Zotero writes and OpenKB handoff must be configured and authorized separately. Installing the package does not start a campaign or migrate prior runs.
- The release covers changes merged through [#188](https://github.com/fr-meyer/millefeuille/pull/188). The separate summary-note safeguards proposed in [#187](https://github.com/fr-meyer/millefeuille/pull/187) are outside this release.

## v0.5.0 (2026-09-07)

### Bug Fixes

- Accept aggregate retrieval source hashes
  ([`e0e3d3d`](https://github.com/fr-meyer/millefeuille/commit/e0e3d3d8c9d0b20902ee67650bb32fe1a8da091e))

- Align provenance validation contracts ([#86](https://github.com/fr-meyer/millefeuille/pull/86),
  [`f41c8c2`](https://github.com/fr-meyer/millefeuille/commit/f41c8c2af77e0b1702c3d32d9489ef3ce2fb37d6))

- Bind PR #102 CLI receipt scope independently
  ([`bda8d23`](https://github.com/fr-meyer/millefeuille/commit/bda8d23fc6da087b3902646a64b5ac26c0115854))

- Bind taxonomy lineage and operation semantics
  ([`3cd4904`](https://github.com/fr-meyer/millefeuille/commit/3cd49042a2818426ec2eb283035c1104f13b4f34))

- Bound taxonomy artifact collections
  ([`c03c077`](https://github.com/fr-meyer/millefeuille/commit/c03c0779d4b97cb962eb4964e4fa8c885c5b3a2a))

- Clarify Zotero credential guidance
  ([`c803191`](https://github.com/fr-meyer/millefeuille/commit/c8031914fc4e6dc4789f37711bdc3b6ad8c2416b))

- Close embedded credential ref bypasses ([#86](https://github.com/fr-meyer/millefeuille/pull/86),
  [`f41c8c2`](https://github.com/fr-meyer/millefeuille/commit/f41c8c2af77e0b1702c3d32d9489ef3ce2fb37d6))

- Complete PR #101 card index state cycle
  ([`353adbb`](https://github.com/fr-meyer/millefeuille/commit/353adbb825dfcaa96547037aa4a1783ad99143a5))

- Complete PR #95 delivery gates
  ([`92fc5f9`](https://github.com/fr-meyer/millefeuille/commit/92fc5f9260ebed45f9246eea33eaee20122494a3))

- Complete PR #97 Windows secure-read gates
  ([`aabf19c`](https://github.com/fr-meyer/millefeuille/commit/aabf19cf97add3ca8e6a7a8e883f042a6899ae8d))

- Complete PR 82 dev merge contract ([#82](https://github.com/fr-meyer/millefeuille/pull/82),
  [`ba7ce07`](https://github.com/fr-meyer/millefeuille/commit/ba7ce07f48732a981be5de5751fa7e34380c84d6))

- Exclude concurrent Windows read mutation
  ([`daf8f07`](https://github.com/fr-meyer/millefeuille/commit/daf8f071f9c27fb4d61a73bf4e83bfc1299aef23))

- Harden legacy migration security contract
  ([`9341cbb`](https://github.com/fr-meyer/millefeuille/commit/9341cbb245a11aa66463ca612118923c600305ce))

- Harden no-call model plan validation
  ([`cec685f`](https://github.com/fr-meyer/millefeuille/commit/cec685fe33808f0ea97684f6036ae0cc6615c93b))

- Harden portable retrieval fallback
  ([`c950bb0`](https://github.com/fr-meyer/millefeuille/commit/c950bb07e6abadfd4d41426ecd0404e99eae49c3))

- Harden portable secure reads on Windows
  ([`408dc69`](https://github.com/fr-meyer/millefeuille/commit/408dc69f43151e23fc0bb5dc214904767a4f1f1f))

- Harden PR79 staged-inode cleanup
  ([`451a7bb`](https://github.com/fr-meyer/millefeuille/commit/451a7bb35048dd5ba7a7b0fc3a1d76cacbfc05e6))

- Harden provenance artifact references ([#86](https://github.com/fr-meyer/millefeuille/pull/86),
  [`f41c8c2`](https://github.com/fr-meyer/millefeuille/commit/f41c8c2af77e0b1702c3d32d9489ef3ce2fb37d6))

- Isolate canonical index publication
  ([`aa95ec7`](https://github.com/fr-meyer/millefeuille/commit/aa95ec7f5c5b14c2ce22c733bfef234f352e5766))

- Make audit replay reservation status-independent
  ([`78deed5`](https://github.com/fr-meyer/millefeuille/commit/78deed526054cc4b5bdac84d8b4280dac09fe143))

- Make staging cleanup tests Windows portable
  ([`fa9d0cc`](https://github.com/fr-meyer/millefeuille/commit/fa9d0ccaaf8ee045a5bbd7a94755d1aa73a11d7a))

- Make transaction staging retryable
  ([`7c372c5`](https://github.com/fr-meyer/millefeuille/commit/7c372c56cf2871f145d28afe3d04feffe2a96b19))

- Normalize PR 82 tracking metadata ([#82](https://github.com/fr-meyer/millefeuille/pull/82),
  [`ba7ce07`](https://github.com/fr-meyer/millefeuille/commit/ba7ce07f48732a981be5de5751fa7e34380c84d6))

- Rederive lifecycle plans during validation
  ([`94aae4b`](https://github.com/fr-meyer/millefeuille/commit/94aae4b41f5716da70c3b11a989e670c03115c33))

- Reject aliased card replacements
  ([`e7f5a12`](https://github.com/fr-meyer/millefeuille/commit/e7f5a129a103fc61aed485259397fdb22557e864))

- Reject empty classification plans cleanly
  ([`b4d83e0`](https://github.com/fr-meyer/millefeuille/commit/b4d83e03f6f4b3f28dc09ebcc3519a9796dcd141))

- Reject multi-pdf staged source-pack intake
  ([#56](https://github.com/fr-meyer/millefeuille/pull/56),
  [`d1add6a`](https://github.com/fr-meyer/millefeuille/commit/d1add6a5b7a9ae16174186dceeb19e38a7ed4f61))

- Reject non-regular optional artifacts
  ([`ead54c8`](https://github.com/fr-meyer/millefeuille/commit/ead54c8d431cd46c9920db9f80c6f899e9067072))

- Reject overlapping provenance refs ([#86](https://github.com/fr-meyer/millefeuille/pull/86),
  [`f41c8c2`](https://github.com/fr-meyer/millefeuille/commit/f41c8c2af77e0b1702c3d32d9489ef3ce2fb37d6))

- Reject padded provenance strings ([#86](https://github.com/fr-meyer/millefeuille/pull/86),
  [`f41c8c2`](https://github.com/fr-meyer/millefeuille/commit/f41c8c2af77e0b1702c3d32d9489ef3ce2fb37d6))

- Remove deprecated Hydra export schema matching
  ([`c654eef`](https://github.com/fr-meyer/millefeuille/commit/c654eef444c59951a3b5e4ca37189339325d673c))

- Remove runtime config warnings
  ([`fc5b330`](https://github.com/fr-meyer/millefeuille/commit/fc5b330634130e44bddc07730e7d707d16e889d4))

- Require complete model provenance fields
  ([`8da415d`](https://github.com/fr-meyer/millefeuille/commit/8da415d11d572f346c74f6f431d5d78d4288394e))

- Require explicit replay state for live authorization
  ([`266eca3`](https://github.com/fr-meyer/millefeuille/commit/266eca32abbfa1b54ca2000076d24a36a11934b7))

- Require source identity at legacy joins
  ([`7ec0cd8`](https://github.com/fr-meyer/millefeuille/commit/7ec0cd8df020d76f302729b85f4915cacfc0e9b3))

- Resolve card index state cycle
  ([`032104d`](https://github.com/fr-meyer/millefeuille/commit/032104d5008f5d42d81bab3a74728a5219f1bf70))

- Restore packaging and config compatibility
  ([`d39b56d`](https://github.com/fr-meyer/millefeuille/commit/d39b56d0d5b87c1ddf53ca0ae90a47485a413f2f))

- Restore rollback governance metadata
  ([`f4e11f5`](https://github.com/fr-meyer/millefeuille/commit/f4e11f53924d113e5ae7f50731961b3a33457b37))

- Scope the Zotero ignore rule to repo root
  ([`f22cfa3`](https://github.com/fr-meyer/millefeuille/commit/f22cfa3d27254075c8031225df7ef1437cba2135))

- Validate generated model plans against schema
  ([`e0cced2`](https://github.com/fr-meyer/millefeuille/commit/e0cced202f5d0f1fdd321f1b93cace2fe1aa4b58))

- **dry-run**: Show outcome-branch preview in combined dry-runs
  ([`51794ca`](https://github.com/fr-meyer/millefeuille/commit/51794ca136dbe8cd258ce3b707e81186b342ad31))

- **status**: Block drifted Zotero substates
  ([`eaa0273`](https://github.com/fr-meyer/millefeuille/commit/eaa02739db64e3edbfc5bb23772357110cf2217d))

- **status**: Preserve incomplete workflow states
  ([`e6ba5f3`](https://github.com/fr-meyer/millefeuille/commit/e6ba5f3fceac659a8ed8011168c716b579ba7324))

- **status**: Stabilize progressive observations
  ([`7b4ea52`](https://github.com/fr-meyer/millefeuille/commit/7b4ea52c503e4bb940e163179e699a1d81c85b91))

### Chores

- Add PR #94 delivery gates
  ([`36fc169`](https://github.com/fr-meyer/millefeuille/commit/36fc1699623fa2148aa69867056ad3d08d562658))

- Add PR 39 post-merge contract
  ([`4e33716`](https://github.com/fr-meyer/millefeuille/commit/4e33716a769236289205e2359c332333fe2bcc95))

- Add PR 54 post-merge contract
  ([`2823554`](https://github.com/fr-meyer/millefeuille/commit/2823554deab684934e979bf5650d0e6d7c1a24f8))

- Add PR merge contract metadata
  ([`8c0fdb8`](https://github.com/fr-meyer/millefeuille/commit/8c0fdb8cbcc9e3928f4baa89356fe64603fed7fa))

- Align dev auto-merge actor
  ([`8d41f53`](https://github.com/fr-meyer/millefeuille/commit/8d41f537f782e2e726ede47c37d1131fa37db03e))

- Align pr-058 release-flow wording ([#58](https://github.com/fr-meyer/millefeuille/pull/58),
  [`6021124`](https://github.com/fr-meyer/millefeuille/commit/602112498dd02ddbc09c5e724292793742d42721))

- Align reconciliation review identity
  ([`b12728f`](https://github.com/fr-meyer/millefeuille/commit/b12728f82102ba6fa5e86cb485b4d3621cb6b265))

- Allow clean dev-lane auto merge
  ([`a56f76a`](https://github.com/fr-meyer/millefeuille/commit/a56f76ab3f0c8b7da3ecba737a5eb786e0743f14))

- Bind PR 71 metadata ([#71](https://github.com/fr-meyer/millefeuille/pull/71),
  [`fd61dbc`](https://github.com/fr-meyer/millefeuille/commit/fd61dbcac385b886d477e1a72861c3db5b9d4279))

- Bind PR 84 post-merge contract
  ([`71273cf`](https://github.com/fr-meyer/millefeuille/commit/71273cfc48f4a8106592ee6feea89e842351a6e2))

- Bind PR79 post-merge contract
  ([`9064b7a`](https://github.com/fr-meyer/millefeuille/commit/9064b7a4039148ca87c39e39846c196b4cd063aa))

- Bootstrap Speculoos Millefeuille planning
  ([`2458264`](https://github.com/fr-meyer/millefeuille/commit/2458264fdc99f82578fe6ad4a110b87b93ec11d5))

- Checkpoint review infrastructure recovery
  ([`5f8a538`](https://github.com/fr-meyer/millefeuille/commit/5f8a5381d62957130a03b9e3fb9f1fa37651b0e0))

- Checkpoint reviewed publication policy
  ([`6b1cc5a`](https://github.com/fr-meyer/millefeuille/commit/6b1cc5a51cc1fd45dad949efde47c9e44248f86a))

- Close acceptance and classification metadata
  ([#64](https://github.com/fr-meyer/millefeuille/pull/64),
  [`eda00b9`](https://github.com/fr-meyer/millefeuille/commit/eda00b941a33a3d0ce6841f46ac8b7d57059fa01))

- Close batch acceptance metadata ([#72](https://github.com/fr-meyer/millefeuille/pull/72),
  [`40db3ff`](https://github.com/fr-meyer/millefeuille/commit/40db3ff7460464d628009a30b0f7f2dd4d752b52))

- Close batch classification metadata ([#74](https://github.com/fr-meyer/millefeuille/pull/74),
  [`1bcafe7`](https://github.com/fr-meyer/millefeuille/commit/1bcafe756c1ff2d9f5020403ce945c6eef7fb343))

- Close classification action metadata ([#76](https://github.com/fr-meyer/millefeuille/pull/76),
  [`50f4cdf`](https://github.com/fr-meyer/millefeuille/commit/50f4cdfb159096afb11d9122023a32fb7fd5841e))

- Close corpus retrieval metadata ([#78](https://github.com/fr-meyer/millefeuille/pull/78),
  [`1cbe0cf`](https://github.com/fr-meyer/millefeuille/commit/1cbe0cfc5b428d5b684117e4c3718a38004c4b95))

- Close PR 36 Speculoos metadata
  ([`8170753`](https://github.com/fr-meyer/millefeuille/commit/817075375b2435e211db1f839c7d6bc18a43955b))

- Close PR 39 metadata
  ([`82920be`](https://github.com/fr-meyer/millefeuille/commit/82920befb1e4b1977c9cd1ccf6d7f4d4f3af9cfe))

- Close PR 41 metadata
  ([`15261f6`](https://github.com/fr-meyer/millefeuille/commit/15261f6fd39d95c5623d1acfcc80811eda8252c1))

- Close PR 43 metadata
  ([`39c9d54`](https://github.com/fr-meyer/millefeuille/commit/39c9d543d190ed125407d9a4593601c817469038))

- Close PR 48 metadata
  ([`ca807bc`](https://github.com/fr-meyer/millefeuille/commit/ca807bc14028db5f83173068f1f19079914a59f7))

- Close PR 50 metadata
  ([`7df18c1`](https://github.com/fr-meyer/millefeuille/commit/7df18c1cb38e8b78891a4c2f58df3bd2b00bf8bf))

- Close PR 52 metadata
  ([`bf0da69`](https://github.com/fr-meyer/millefeuille/commit/bf0da69a3f5cfd6c672384ed9e1d02f951d86523))

- Close PR 54 metadata
  ([`c83d5a7`](https://github.com/fr-meyer/millefeuille/commit/c83d5a7f8770c4f6393ca159b10a95aa8da9335f))

- Close PR 65 Speculoos metadata ([#66](https://github.com/fr-meyer/millefeuille/pull/66),
  [`9dcbbed`](https://github.com/fr-meyer/millefeuille/commit/9dcbbed58863834d1c6b590a065b4450f715298e))

- Close PR 67 Speculoos metadata ([#68](https://github.com/fr-meyer/millefeuille/pull/68),
  [`d5b1d0f`](https://github.com/fr-meyer/millefeuille/commit/d5b1d0faf4038055ffc9e952ec1c0a27704a1f72))

- Close PR 69 Speculoos metadata ([#70](https://github.com/fr-meyer/millefeuille/pull/70),
  [`49c5c23`](https://github.com/fr-meyer/millefeuille/commit/49c5c23690a5bb2fba5832ae77053ffb830837eb))

- Close PR 79 and PR 80 metadata
  ([`22b5c3b`](https://github.com/fr-meyer/millefeuille/commit/22b5c3b19f48086a88d0d768e50cad8149793a3c))

- Close PR 82 delivery metadata ([#83](https://github.com/fr-meyer/millefeuille/pull/83),
  [`0dd6124`](https://github.com/fr-meyer/millefeuille/commit/0dd6124ea604ae49a57e54e6755716af4d386756))

- Close PR 84 delivery metadata
  ([`200dba8`](https://github.com/fr-meyer/millefeuille/commit/200dba82422eb8273cd47ddab3468ddcccf004a7))

- Close strict model provenance delivery ([#87](https://github.com/fr-meyer/millefeuille/pull/87),
  [`a1b4397`](https://github.com/fr-meyer/millefeuille/commit/a1b4397fc85eefd5400424d08fde427d5d1ff89d))

- Correct PR80 auto-merge actor
  ([`dbd12ed`](https://github.com/fr-meyer/millefeuille/commit/dbd12ed10b95688ca8b22701c86914f7fe251f2d))

- Correct reconciliation gates
  ([`f33575e`](https://github.com/fr-meyer/millefeuille/commit/f33575efeca03631f1c30c47e0df6e433549a61e))

- Finalize pr-057 merge contract ([#57](https://github.com/fr-meyer/millefeuille/pull/57),
  [`cbe60b8`](https://github.com/fr-meyer/millefeuille/commit/cbe60b8916d231c484ad44cec11498c1146a5f86))

- Formalize review policy metadata for cleanup
  ([`d6843f1`](https://github.com/fr-meyer/millefeuille/commit/d6843f102632d280a4b24557d5a41b0011542cbf))

- Make Speculoos path metadata portable ([#65](https://github.com/fr-meyer/millefeuille/pull/65),
  [`b1733e3`](https://github.com/fr-meyer/millefeuille/commit/b1733e3f0687bfd41b6abcd33a2fc270abb38f58))

- Mark reconciliation ready for review
  ([`6ecd12c`](https://github.com/fr-meyer/millefeuille/commit/6ecd12c49fd69d5204d293bf68079e036776d98b))

- Reconcile delivery ledgers
  ([`c022b72`](https://github.com/fr-meyer/millefeuille/commit/c022b72d99499590b1112e12f244506812e8ee5a))

- Reconcile merged Speculoos ledgers ([#67](https://github.com/fr-meyer/millefeuille/pull/67),
  [`1d01c8c`](https://github.com/fr-meyer/millefeuille/commit/1d01c8cc9079c93a7cfd0599298ab1a7b4414912))

- Record PR 39 publication
  ([`be88e1e`](https://github.com/fr-meyer/millefeuille/commit/be88e1e30217e30961ea94afcd083ce5c1950d65))

- Record PR 47 publication
  ([`8f945be`](https://github.com/fr-meyer/millefeuille/commit/8f945bece299d36c546d67e99e5dc434b1dd54b5))

- Record pr 48 publication metadata
  ([`5ccbdc1`](https://github.com/fr-meyer/millefeuille/commit/5ccbdc1f04c68dbee340d39db83ba45c625bea09))

- Record pr 49 publication metadata
  ([`2d41a38`](https://github.com/fr-meyer/millefeuille/commit/2d41a389a1717694872056c878bf37a47687f5f8))

- Record PR 50 publication metadata
  ([`b873035`](https://github.com/fr-meyer/millefeuille/commit/b8730353f6580916168dba0e404b31efbd5e6384))

- Record PR 51 publication metadata
  ([`d0c12d7`](https://github.com/fr-meyer/millefeuille/commit/d0c12d72ee4af6c2de83114284b461120e19c086))

- Record PR 52 publication metadata
  ([`9cbae63`](https://github.com/fr-meyer/millefeuille/commit/9cbae6344321013ba2df30cafbde35ccdc14d1e1))

- Record PR 53 publication metadata
  ([`b2f7e80`](https://github.com/fr-meyer/millefeuille/commit/b2f7e80e624e6f47d14c91e5d84a61822e489cc4))

- Record PR 54 publication metadata
  ([`de5852f`](https://github.com/fr-meyer/millefeuille/commit/de5852f2dd61859d14ef218552f50e3c024db1b3))

- Record PR 55 publication metadata
  ([`9512793`](https://github.com/fr-meyer/millefeuille/commit/95127934d1ecf7a6516ea2aeb169ec8604620cc7))

- Record PR 58 publication metadata ([#58](https://github.com/fr-meyer/millefeuille/pull/58),
  [`6021124`](https://github.com/fr-meyer/millefeuille/commit/602112498dd02ddbc09c5e724292793742d42721))

- Record PR 65 publication metadata ([#65](https://github.com/fr-meyer/millefeuille/pull/65),
  [`b1733e3`](https://github.com/fr-meyer/millefeuille/commit/b1733e3f0687bfd41b6abcd33a2fc270abb38f58))

- Record PR 73 publication metadata ([#73](https://github.com/fr-meyer/millefeuille/pull/73),
  [`44b027c`](https://github.com/fr-meyer/millefeuille/commit/44b027c4b4e082df1747a3542909c4e070f9c6b2))

- Record PR 75 publication metadata ([#75](https://github.com/fr-meyer/millefeuille/pull/75),
  [`5a153d2`](https://github.com/fr-meyer/millefeuille/commit/5a153d2634c2679d3a72a057c22f773504dda73a))

- Record PR 77 publication metadata ([#77](https://github.com/fr-meyer/millefeuille/pull/77),
  [`1e8ba58`](https://github.com/fr-meyer/millefeuille/commit/1e8ba5849ba6abb67ad5b4677e83236b311a06d3))

- Record PR 84 publication
  ([`2696197`](https://github.com/fr-meyer/millefeuille/commit/2696197be18f16f2ded753370dcab6cf07df01d6))

- Record reconciliation pull request
  ([`0fa558d`](https://github.com/fr-meyer/millefeuille/commit/0fa558d4d84e5189205128afd989f2d25618a39d))

- Refresh lifecycle plan review evidence
  ([`3386299`](https://github.com/fr-meyer/millefeuille/commit/33862992828b860e0524fd48704738683c56bbac))

- Refresh PR 58 publication metadata ([#58](https://github.com/fr-meyer/millefeuille/pull/58),
  [`6021124`](https://github.com/fr-meyer/millefeuille/commit/602112498dd02ddbc09c5e724292793742d42721))

- Refresh pr-057 publication metadata ([#57](https://github.com/fr-meyer/millefeuille/pull/57),
  [`cbe60b8`](https://github.com/fr-meyer/millefeuille/commit/cbe60b8916d231c484ad44cec11498c1146a5f86))

- Sync PR 54 head metadata
  ([`112cdea`](https://github.com/fr-meyer/millefeuille/commit/112cdeada6aed3d788bf7a602703f56d69816b7c))

- Sync PR 56 repo-local metadata ([#56](https://github.com/fr-meyer/millefeuille/pull/56),
  [`d1add6a`](https://github.com/fr-meyer/millefeuille/commit/d1add6a5b7a9ae16174186dceeb19e38a7ed4f61))

- Sync PR 63 continuation metadata ([#63](https://github.com/fr-meyer/millefeuille/pull/63),
  [`43af99f`](https://github.com/fr-meyer/millefeuille/commit/43af99fe66abf93185b2533c351a466388a65d52))

- Sync PR 63 metadata ([#63](https://github.com/fr-meyer/millefeuille/pull/63),
  [`43af99f`](https://github.com/fr-meyer/millefeuille/commit/43af99fe66abf93185b2533c351a466388a65d52))

- Sync PR 67 publication metadata ([#67](https://github.com/fr-meyer/millefeuille/pull/67),
  [`1d01c8c`](https://github.com/fr-meyer/millefeuille/commit/1d01c8cc9079c93a7cfd0599298ab1a7b4414912))

- Sync PR 69 review metadata ([#69](https://github.com/fr-meyer/millefeuille/pull/69),
  [`3754c4a`](https://github.com/fr-meyer/millefeuille/commit/3754c4ada646e2812489746f54742351828df39c))

- Sync PR 82 metadata ([#82](https://github.com/fr-meyer/millefeuille/pull/82),
  [`ba7ce07`](https://github.com/fr-meyer/millefeuille/commit/ba7ce07f48732a981be5de5751fa7e34380c84d6))

- Sync pr-057 publication metadata ([#57](https://github.com/fr-meyer/millefeuille/pull/57),
  [`cbe60b8`](https://github.com/fr-meyer/millefeuille/commit/cbe60b8916d231c484ad44cec11498c1146a5f86))

- Sync pr-058 publication metadata ([#58](https://github.com/fr-meyer/millefeuille/pull/58),
  [`6021124`](https://github.com/fr-meyer/millefeuille/commit/602112498dd02ddbc09c5e724292793742d42721))

- Sync pr-059 publication metadata ([#59](https://github.com/fr-meyer/millefeuille/pull/59),
  [`7187e26`](https://github.com/fr-meyer/millefeuille/commit/7187e2652bd1b16292eb73fdcd5cc2c01658ea02))

- Sync pr-060 publication metadata ([#60](https://github.com/fr-meyer/millefeuille/pull/60),
  [`9671761`](https://github.com/fr-meyer/millefeuille/commit/96717617811703d8327b1f4575aa000fd80b49c7))

- Sync pr-061 publication metadata ([#61](https://github.com/fr-meyer/millefeuille/pull/61),
  [`c81f025`](https://github.com/fr-meyer/millefeuille/commit/c81f0256b577b18145961a2b828163088bc7e094))

- Sync pr-062 publication metadata ([#62](https://github.com/fr-meyer/millefeuille/pull/62),
  [`16f904b`](https://github.com/fr-meyer/millefeuille/commit/16f904be6212ade3c0d8b19acd9d1ccc8b81bbf1))

- **speculoos**: Add PR 107 publication packet
  ([`dec6b8c`](https://github.com/fr-meyer/millefeuille/commit/dec6b8c1065abb0fa431d1edc9e4984e4e43e1e8))

- **speculoos**: Register status observability task
  ([`8cd39e8`](https://github.com/fr-meyer/millefeuille/commit/8cd39e8f8792f47e46dfa27c32d6a6f9e4b8d34a))

### Code Style

- Wrap outcome tag removal lines
  ([`9c40f47`](https://github.com/fr-meyer/millefeuille/commit/9c40f4742e6517ece01efc0481b23a0c8cb21f89))

### Continuous Integration

- Enable python-semantic-release on main after tests
  ([`080c93f`](https://github.com/fr-meyer/millefeuille/commit/080c93f89c5fa4e567f94a0eb04210ecef972ec5))

- Retire broken automatic CodeRabbit trigger
  ([`f7078d9`](https://github.com/fr-meyer/millefeuille/commit/f7078d980dce6f8859fe99db0bd01869b88cd26b))

- Retire remaining CodeRabbit workflows
  ([`31a7fca`](https://github.com/fr-meyer/millefeuille/commit/31a7fca5f16597745eda08925e4cc1b6dec2cfb7))

- Run python-semantic-release via pip instead of third-party action
  ([`9e1eb0a`](https://github.com/fr-meyer/millefeuille/commit/9e1eb0a813a19935b5575d3cab8fc8fe4a2061e7))

### Documentation

- Add delivery evidence templates
  ([`2d25ea8`](https://github.com/fr-meyer/millefeuille/commit/2d25ea819bb966f87ae85b06cfbf98ddd3fe5ffd))

- Bind PR80 policy evidence
  ([`0538e0a`](https://github.com/fr-meyer/millefeuille/commit/0538e0a4574b24d193d5fa720cd08ca0ecd15484))

- Clarify exact-head evidence binding
  ([`8956e05`](https://github.com/fr-meyer/millefeuille/commit/8956e05e152500c9fb8ccdf9501de65a634b977f))

- Complete PR #96 delivery gates
  ([`18e7309`](https://github.com/fr-meyer/millefeuille/commit/18e73094c1f93a12f8661a6a57b3347dbd051c44))

- Define legacy lifecycle migration contract
  ([`9597ebe`](https://github.com/fr-meyer/millefeuille/commit/9597ebe917e66fcdc78ea8736b729fdfda47f0d0))

- Define Millefeuille pipeline contracts
  ([`934e1bc`](https://github.com/fr-meyer/millefeuille/commit/934e1bc650e2ce3681c46b60da6825dde6714d88))

- Define Millefeuille product vision
  ([`9f4174a`](https://github.com/fr-meyer/millefeuille/commit/9f4174acb0e4f313a62d6aa4892b19b00a21c9f9))

- Prepare PR 39 publication packet
  ([`d8c439c`](https://github.com/fr-meyer/millefeuille/commit/d8c439caea51f4cabf0dfb386903c826e86fb9e8))

### Features

- Add acceptance and classification preview stages
  ([#63](https://github.com/fr-meyer/millefeuille/pull/63),
  [`43af99f`](https://github.com/fr-meyer/millefeuille/commit/43af99fe66abf93185b2533c351a466388a65d52))

- Add approved-live receipt controls
  ([`7590626`](https://github.com/fr-meyer/millefeuille/commit/75906261f5c22902dbad48611882f79250b4c1b5))

- Add artifact package overrides
  ([`dacbea7`](https://github.com/fr-meyer/millefeuille/commit/dacbea7f6730b82213f9b367084fd0cd16bef147))

- Add artifact status inspection
  ([`d5616c8`](https://github.com/fr-meyer/millefeuille/commit/d5616c8f7962d67dcd8ee991110e8cdf95c02997))

- Add card fixtures ([#61](https://github.com/fr-meyer/millefeuille/pull/61),
  [`c81f025`](https://github.com/fr-meyer/millefeuille/commit/c81f0256b577b18145961a2b828163088bc7e094))

- Add corpus-aware artifact retrieval ([#77](https://github.com/fr-meyer/millefeuille/pull/77),
  [`1e8ba58`](https://github.com/fr-meyer/millefeuille/commit/1e8ba5849ba6abb67ad5b4677e83236b311a06d3))

- Add deterministic batch retrieval
  ([`de82928`](https://github.com/fr-meyer/millefeuille/commit/de829283743996d0bbf57bc6a2a9d3a3ffc3c523))

- Add deterministic offline batch classification
  ([#73](https://github.com/fr-meyer/millefeuille/pull/73),
  [`44b027c`](https://github.com/fr-meyer/millefeuille/commit/44b027c4b4e082df1747a3542909c4e070f9c6b2))

- Add evidence-safe staging quarantine
  ([`4a6254f`](https://github.com/fr-meyer/millefeuille/commit/4a6254f3440397432be5d37c722de68f139bb8b7))

- Add executable Millefeuille contracts
  ([`77b3b3c`](https://github.com/fr-meyer/millefeuille/commit/77b3b3cb2b83c479124758196dbb51dbc93064c6))

- Add fail-closed operator preflight
  ([`1175047`](https://github.com/fr-meyer/millefeuille/commit/117504716ab84b67a8ccd9e48bda427977c290fb))

- Add fixture source-pack intake
  ([`ba207aa`](https://github.com/fr-meyer/millefeuille/commit/ba207aabae8dd341c44afaa92ee5e548a49a7543))

- Add governed taxonomy registry
  ([`e88432b`](https://github.com/fr-meyer/millefeuille/commit/e88432bf7650236413d849a04fa145083eceaa90))

- Add index fixtures ([#62](https://github.com/fr-meyer/millefeuille/pull/62),
  [`16f904b`](https://github.com/fr-meyer/millefeuille/commit/16f904be6212ade3c0d8b19acd9d1ccc8b81bbf1))

- Add lifecycle tag migration previews
  ([`8aae996`](https://github.com/fr-meyer/millefeuille/commit/8aae9961c772d10d6d0cfd57fe568baa1c24a122))

- Add no-call summary execution plans
  ([`3d60010`](https://github.com/fr-meyer/millefeuille/commit/3d600107101aef51e0ab91b61dcf102341065e59))

- Add offline batch acceptance ([#71](https://github.com/fr-meyer/millefeuille/pull/71),
  [`fd61dbc`](https://github.com/fr-meyer/millefeuille/commit/fd61dbcac385b886d477e1a72861c3db5b9d4279))

- Add offline batch classification ([#73](https://github.com/fr-meyer/millefeuille/pull/73),
  [`44b027c`](https://github.com/fr-meyer/millefeuille/commit/44b027c4b4e082df1747a3542909c4e070f9c6b2))

- Add offline classification actions ([#75](https://github.com/fr-meyer/millefeuille/pull/75),
  [`5a153d2`](https://github.com/fr-meyer/millefeuille/commit/5a153d2634c2679d3a72a057c22f773504dda73a))

- Add resumable offline stage previews ([#63](https://github.com/fr-meyer/millefeuille/pull/63),
  [`43af99f`](https://github.com/fr-meyer/millefeuille/commit/43af99fe66abf93185b2533c351a466388a65d52))

- Add route-selection fixtures ([#58](https://github.com/fr-meyer/millefeuille/pull/58),
  [`6021124`](https://github.com/fr-meyer/millefeuille/commit/602112498dd02ddbc09c5e724292793742d42721))

- Add source-pack artifact-root writing
  ([`1b0c8a8`](https://github.com/fr-meyer/millefeuille/commit/1b0c8a893faa6ef54967f45253e63548f2c78689))

- Add source-pack extraction fixtures ([#57](https://github.com/fr-meyer/millefeuille/pull/57),
  [`cbe60b8`](https://github.com/fr-meyer/millefeuille/commit/cbe60b8916d231c484ad44cec11498c1146a5f86))

- Add strict model provenance materialization
  ([#86](https://github.com/fr-meyer/millefeuille/pull/86),
  [`f41c8c2`](https://github.com/fr-meyer/millefeuille/commit/f41c8c2af77e0b1702c3d32d9489ef3ce2fb37d6))

- Add structure fixtures ([#59](https://github.com/fr-meyer/millefeuille/pull/59),
  [`7187e26`](https://github.com/fr-meyer/millefeuille/commit/7187e2652bd1b16292eb73fdcd5cc2c01658ea02))

- Add summary fixtures ([#60](https://github.com/fr-meyer/millefeuille/pull/60),
  [`9671761`](https://github.com/fr-meyer/millefeuille/commit/96717617811703d8327b1f4575aa000fd80b49c7))

- Complete PR #100 artifact package overrides
  ([`48e4726`](https://github.com/fr-meyer/millefeuille/commit/48e47265ce8c927a6a874223793a59f51ad8d7aa))

- Complete PR #102 approved-live receipts
  ([`d28ba10`](https://github.com/fr-meyer/millefeuille/commit/d28ba10f8627331d5505728a332105f8e188273f))

- Complete PR #103 governed taxonomy registry
  ([`e148c85`](https://github.com/fr-meyer/millefeuille/commit/e148c85f335dbc4a39a927ff79c37ab31984135f))

- Hard rename project to Millefeuille
  ([`8adeba3`](https://github.com/fr-meyer/millefeuille/commit/8adeba3dd53cf7daf4f162c69da404095be178a6))

- Select GPT-5.6 Sol for summary profiles ([#82](https://github.com/fr-meyer/millefeuille/pull/82),
  [`ba7ce07`](https://github.com/fr-meyer/millefeuille/commit/ba7ce07f48732a981be5de5751fa7e34380c84d6))

- Support same-item multi-PDF source packs ([#69](https://github.com/fr-meyer/millefeuille/pull/69),
  [`3754c4a`](https://github.com/fr-meyer/millefeuille/commit/3754c4ada646e2812489746f54742351828df39c))

- Wire source-pack intake into staged handoff
  ([#56](https://github.com/fr-meyer/millefeuille/pull/56),
  [`d1add6a`](https://github.com/fr-meyer/millefeuille/commit/d1add6a5b7a9ae16174186dceeb19e38a7ed4f61))

- Write dry-run artifact indexes
  ([`ea60c95`](https://github.com/fr-meyer/millefeuille/commit/ea60c95f12c86fba1835307bbeee131ebe84f35c))

- **status**: Add strict observability joins
  ([`a6907eb`](https://github.com/fr-meyer/millefeuille/commit/a6907eb935f180a8fbbbd33a0cc28581dcc5f3a1))

### Refactoring

- Streamline error handling in pagination tests and improve logging messages across multiple files
  ([`46d1ea8`](https://github.com/fr-meyer/millefeuille/commit/46d1ea8b30fbf788540adc7c79e282e2c3e0192c))

### Testing

- Add cross-platform CI coverage
  ([`f5e073c`](https://github.com/fr-meyer/millefeuille/commit/f5e073cf384e69065fc968e56f9f9b3365ca45ad))

- Add offline OpenKB acceptance summary
  ([`aab83c8`](https://github.com/fr-meyer/millefeuille/commit/aab83c847ced015a3bca0555bccf62b2e4a196b7))

- Add OpenKB source drift guard
  ([`5d8d2ca`](https://github.com/fr-meyer/millefeuille/commit/5d8d2ca1b31ddf2190946636f323cc9e1e1d5ac0))

- Add redacted fixture acceptance assertions
  ([`d9fd963`](https://github.com/fr-meyer/millefeuille/commit/d9fd9637a71d32e2ba64308384249054d8dfdc9e))

- Add redacted live handoff fixture rows
  ([`d28cca6`](https://github.com/fr-meyer/millefeuille/commit/d28cca63e27c82a6dfb4d5197cffe3b05bf873f3))

- Add redacted OpenKB handoff fixture README
  ([`0e3c893`](https://github.com/fr-meyer/millefeuille/commit/0e3c89314d5598318d9e62f6fcc50c868f85affe))

- Add redacted OpenKB outcome fixture rows
  ([`28c9acc`](https://github.com/fr-meyer/millefeuille/commit/28c9acc182f7fcc0a8661cfb1ec8482aac4cd3f9))

- Add redacted preview handoff fixture rows
  ([`48dfd93`](https://github.com/fr-meyer/millefeuille/commit/48dfd93bfaafa85dc38d3b98c125ecd71c85c6f6))

- Complete PR #99 cross-platform CI gates
  ([`251048a`](https://github.com/fr-meyer/millefeuille/commit/251048afb0e0e90b3a17c11291767526b553be0f))

- Enforce public artifact safety scans
  ([`46c1116`](https://github.com/fr-meyer/millefeuille/commit/46c1116b51a90d53c9f81eb8be455f91199cd43c))

- Enforce repository-local delivery links
  ([`acdd0e7`](https://github.com/fr-meyer/millefeuille/commit/acdd0e7a8b7ebd0fbbf08f6f25ace776d60f89a5))

- Fix Windows CI portability checks
  ([`e1d1ad0`](https://github.com/fr-meyer/millefeuille/commit/e1d1ad0c23a4c4175d5a7863b1faba849a4cc0fa))

- Keep PR #102 root identity lexical on Windows
  ([`882a156`](https://github.com/fr-meyer/millefeuille/commit/882a1561becd87359947d407655c2ffa1651c3f5))

- Record Millefeuille live golden run evidence
  ([`6b6a42e`](https://github.com/fr-meyer/millefeuille/commit/6b6a42ef52823e171bda58a111607858008dbc82))

- Wrap pagination test comprehensions
  ([`574a089`](https://github.com/fr-meyer/millefeuille/commit/574a089bf4da5a5d9c66c16b60e948d741fd1074))

- **status**: Accept portable snapshot failures
  ([`6363cdc`](https://github.com/fr-meyer/millefeuille/commit/6363cdcd6daa4d53f3934b39c2ace8f7af35e5de))

- **status**: Cover unobserved Zotero substates
  ([`6edb765`](https://github.com/fr-meyer/millefeuille/commit/6edb7653f8fe675379c66d38f10b69499f805070))


## v0.4.0 (2026-04-20)

### Bug Fixes

- Correct Hydra exit codes and tighten CodeRabbit workflows
  ([`d5c6a5b`](https://github.com/fr-meyer/millefeuille/commit/d5c6a5b2de73c7ee3ffa40d9ed41eebcda531f7a))

- Raise when OCR client missing during batch polling
  ([`6eba708`](https://github.com/fr-meyer/millefeuille/commit/6eba708e6233353c3b03d460612df7662b9389a4))

- **actions**: Pin reusable workflow to full commit SHA
  ([`8025142`](https://github.com/fr-meyer/millefeuille/commit/8025142158546c506f2ba4aeaeaacb939266ae06))

- **actions**: Pin workflow refs to full commit SHA
  ([`6045666`](https://github.com/fr-meyer/millefeuille/commit/6045666defc204eb41c9c9a5c429cba7d651487b))

- **ci**: Gate manual CodeRabbit runs for forks
  ([`2bfc190`](https://github.com/fr-meyer/millefeuille/commit/2bfc1901b7c674ff752e1acdb2e2edc60500f6d3))

- **ci**: Isolate CodeRabbit comment trigger concurrency
  ([`3688026`](https://github.com/fr-meyer/millefeuille/commit/3688026546e16e18377a9b415743a1c88ab5caeb))

- **ci**: Keep adjudication PR docs-only
  ([`1d4d6bd`](https://github.com/fr-meyer/millefeuille/commit/1d4d6bd6bdd809b4841a4a935c6078b2a75ab528))

- **ci**: Narrow coderabbit comment-trigger permissions
  ([`f358855`](https://github.com/fr-meyer/millefeuille/commit/f35885513f5945a8db9f4cfb64bfd79cfcff5d3c))

- **ci**: Point CodeRabbit callers to published shared workflow
  ([`d532953`](https://github.com/fr-meyer/millefeuille/commit/d532953e597e64a9597e6610953de8200582b0c5))

- **ci**: Repair shared CodeRabbit workflow pin
  ([`cabbf6c`](https://github.com/fr-meyer/millefeuille/commit/cabbf6c03ffec50eb262d9dcce2c115892fcac2c))

- **ci**: Repin caller workflows to published reusable SHA
  ([`d0577fb`](https://github.com/fr-meyer/millefeuille/commit/d0577fb2469abe93e209b649c7b11f25658cc3b6))

- **ci**: Repin CodeRabbit workflow callers
  ([`73c8ee2`](https://github.com/fr-meyer/millefeuille/commit/73c8ee2fbdb8e104953b44f47f188f27d209f42b))

- **ci**: Repin shared CodeRabbit workflow
  ([`0e33706`](https://github.com/fr-meyer/millefeuille/commit/0e33706d5b1e02ca43813d7bd1f54b4c2855a7de))

- **ci**: Tighten comment trigger perms and add manual job timeouts
  ([`70f9416`](https://github.com/fr-meyer/millefeuille/commit/70f941664cc6143c381d4d2ef43d8ec280a2c199))

- **ci**: Trigger CodeRabbit automation from review summaries safely
  ([`9e0efda`](https://github.com/fr-meyer/millefeuille/commit/9e0efdaab7f1949235032f2e57054b1a433de5e6))

### Chores

- Align CodeRabbit workflows, docs, and packaging defaults
  ([`f22a814`](https://github.com/fr-meyer/millefeuille/commit/f22a81480a752c1240b093e1866c86b528739e8f))

- Downgrade version to 0.4.0 in pyproject.toml and README
  ([`4353a15`](https://github.com/fr-meyer/millefeuille/commit/4353a157d88686d2a49084595f2d9de67d5da1aa))

- Update version to 0.5.0 in pyproject.toml and README
  ([`991bd6e`](https://github.com/fr-meyer/millefeuille/commit/991bd6e63b7f024fad291a6daea0bd3b25a2565f))

- **ci**: Bump agent-toolkit workflow pin
  ([`da82b22`](https://github.com/fr-meyer/millefeuille/commit/da82b229dc10645c6733771709df2c8ee4791d25))

- **ci**: Sync workflows to latest agent-toolkit starter templates
  ([`c624951`](https://github.com/fr-meyer/millefeuille/commit/c6249518236a8234b09921edfef467827f3137da))

### Continuous Integration

- Add concurrency to CodeRabbit PR automation workflows
  ([`c735605`](https://github.com/fr-meyer/millefeuille/commit/c735605f7495ef557edc09159477734f3caa6b64))

- Drop unused issues read from coderabbit PR trigger workflow
  ([`c101fc0`](https://github.com/fr-meyer/millefeuille/commit/c101fc0d5c04a9864d78949b253be6839031b034))

- Pin coderabbit workflow and add comment trigger
  ([`1d3b689`](https://github.com/fr-meyer/millefeuille/commit/1d3b68950a6666e202f87eeb42a1c94afeab21e0))

- Scope comment trigger to coderabbit bot
  ([`23c39d0`](https://github.com/fr-meyer/millefeuille/commit/23c39d04442b2b8ab7bdf04883bbff414ae8dc6e))

- Sync coderabbit workflows from agent-toolkit
  ([`fe86b9c`](https://github.com/fr-meyer/millefeuille/commit/fe86b9ca7809d2e3df6882c3369e47b3712e9cc2))

- Use workflow inputs in manual CodeRabbit concurrency group
  ([`09712bd`](https://github.com/fr-meyer/millefeuille/commit/09712bd586a719d2389799a632fdb9e4abbf9aa4))

### Documentation

- Align divergence note with identical coderabbit workflow pins
  ([`c576da6`](https://github.com/fr-meyer/millefeuille/commit/c576da6fcdffacf1b09ee96006e8b78e16365eec))

- Correct pinned-ref summary and refine workflow review questions
  ([`cac010c`](https://github.com/fr-meyer/millefeuille/commit/cac010c68f8524c2462fcbb505146c4d91d4b137))

- Pin workflow refs to commit in normalization patch
  ([`d438960`](https://github.com/fr-meyer/millefeuille/commit/d43896028799637998da7eac8f730a2f957d7849))

- Remove legacy shared workflow review artifacts
  ([`f603f24`](https://github.com/fr-meyer/millefeuille/commit/f603f247bbcc7b901df9f35f987549918e4f0e2d))

- Update shared workflow review patch and divergence notes
  ([`7fa48ee`](https://github.com/fr-meyer/millefeuille/commit/7fa48ee62a5aa91fb8a3587385e2abd705cf2f52))

- **ci**: Review shared workflow divergence from fr-meyer/agent-toolkit@1898849
  ([`322a1c8`](https://github.com/fr-meyer/millefeuille/commit/322a1c89a41fecab2d92498cc02ad50e410f963a))

- **ci**: Review shared workflow divergence from fr-meyer/agent-toolkit@475efc8
  ([`2d6785e`](https://github.com/fr-meyer/millefeuille/commit/2d6785e57626fae15dc12d4fa25a837230f9bccf))

- **ci**: Review shared workflow divergence from fr-meyer/agent-toolkit@5da8303
  ([`99007d3`](https://github.com/fr-meyer/millefeuille/commit/99007d3f881b944e1f7f8d668b5979e423173b99))

- **ci**: Review shared workflow divergence from fr-meyer/agent-toolkit@74ed944
  ([`bb3d4f5`](https://github.com/fr-meyer/millefeuille/commit/bb3d4f5cc8acf80239ad98a2b61ec60e61683648))

- **ci**: Review shared workflow divergence from fr-meyer/agent-toolkit@d460cee
  ([`999071e`](https://github.com/fr-meyer/millefeuille/commit/999071e34521085640ce4b6ffd807258bb802cf6))

- **ci**: Review shared workflow divergence from fr-meyer/agent-toolkit@d479814
  ([`db38731`](https://github.com/fr-meyer/millefeuille/commit/db387318acc55fd79c65407bb5fe66679bfb5836))

### Refactoring

- **ci**: Split CodeRabbit workflow triggers
  ([`5d33426`](https://github.com/fr-meyer/millefeuille/commit/5d334263013736004e7416444bf9a3808b202498))


## v0.3.0 (2026-03-31)


## v0.2.0 (2026-03-31)


## v0.1.0 (2026-02-12)

- Initial Release
