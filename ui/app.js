const $ = id => document.getElementById(id);
const W = {
  tagline: ['筛片', 'footage triage'],
  viewRun: ['筛选', 'Sift'], viewLib: ['素材库', 'Library'], viewFind: ['找素材', 'Find clips'],
  openDrawer: ['筛选新素材', 'Sift new footage'], drawerTitle: ['筛选预设', 'Sifting presets'],
  drawerSub: ['选场景和文件夹，让 Gemini 先把素材看一遍，右边就能搜。', 'Pick a scenario and a folder; Gemini looks through the footage once, then search on the right.'],
  runPill: ['正在筛选 {done}/{total}', 'Sifting {done}/{total}'], backFind: ['← 返回找素材', '← Back to search'], openFirst: ['在左边选场景和文件夹，开始筛选', 'Pick a scenario and folder on the left to start'], viewAgents: ['接入 Agent', 'Agents'],
  settings: ['设置', 'Settings'], keyWhat: ['Sift 用你自己的 Gemini API Key 来看素材、AI 找和回答提问。', 'Sift uses your own Gemini API key to look at clips, run AI search and answer questions.'],
  testKey: ['测试并保存', 'Test and save'], removeKey: ['移除已保存的 Key', 'Remove saved key'], chooseFf: ['指定 FFmpeg 文件夹…', 'Choose FFmpeg folder…'],
  keyStep1: ['打开 Google AI Studio 免费申请：', 'Get a free key at Google AI Studio:'], keyStep2: ['点 Create API key，复制生成的 Key', 'Click Create API key and copy it'],
  keyStep3: ['粘贴到上面，点「测试并保存」', 'Paste it above and click Test and save'],
  keyQuota: ['免费额度按天重置。筛选每条素材大约用 1–3 次请求，AI 找每 20 条素材 1 次请求，额度用完第二天恢复。', 'The free quota resets daily. Sifting uses about 1–3 requests per clip; AI search about 1 per 20 clips.'],
  keyPrivacyText: ['Key 只保存在这台电脑上（{file}），只会发给 Google。', 'The key stays on this computer ({file}) and is only sent to Google.'],
  stNone: ['未设置', 'Not set'], stSaved: ['已保存 ····{tail}', 'Saved ····{tail}'], stSavedPlain: ['已保存', 'Saved'], stOk: ['可用', 'Ready'], stMissing: ['未找到', 'Not found'],
  testing: ['正在测试…', 'Testing…'], keyOk: ['可以用，已保存。', 'Works and saved.'], keyRemoved: ['已移除', 'Removed'],
  key_bad: ['这个 Key 不对，请重新复制完整的 Key。', 'That key is not valid. Copy the full key again.'],
  key_no_access: ['这个 Key 没有权限使用 Gemini Decisions，换一个 AI Studio 里新建的 Key 试试。', 'This key cannot use Gemini Decisions. Try a new key from AI Studio.'],
  key_quota: ['Key 是对的，但今天的额度已经用完，明天会恢复。', 'The key works, but today’s quota is used up. It resets tomorrow.'],
  key_no_model: ['Key 是对的，但找不到 Decisions 模型，请更新 Sift。', 'The key works, but the Decisions model was not found. Update Sift.'],
  key_network: ['连不上 Google，请检查网络或代理。', 'Cannot reach Google. Check your network or proxy.'], key_other: ['测试失败：', 'Test failed: '],
  keyLineOk: ['Gemini Key：已保存 ✓', 'Gemini key: saved ✓'], keyLineNone: ['还没有 Gemini Key', 'No Gemini key yet'], change: ['更改', 'Change'], setUp: ['去设置', 'Set up'],
  needKeyRun: ['开始筛选需要 Gemini API Key，先在这里设置好。', 'Sifting needs a Gemini API key. Set it up here first.'],
  needKeySearch: ['AI 找和提问需要 Gemini API Key，先在这里设置好。', 'AI search and questions need a Gemini API key. Set it up here first.'],
  cardTitle: ['先设置 Gemini API Key', 'Set up your Gemini API key first'], cardText: ['免费申请，复制粘贴，测试一下就好，大约 1 分钟。', 'Free to get: copy, paste, test. About a minute.'],
  saveKey: ['记住', 'Remember'], keySaved: ['已记住，下次不用再填；Agent 调用时也会用这个 Key', 'Saved; the app and your agents will use it from now on'], key_empty: ['先填入 API Key', 'Enter the API key first'],
  key_invalid_format: ['API Key 含有中文、全角字符或空格，请从 Google AI Studio 重新复制实际密钥。', 'The API key contains unsupported characters. Copy the actual key from Google AI Studio.'],
  agentsTitle: ['把 Sift 接进你的 Agent', 'Use Sift from your agent'],
  agentsSub: ['接入后，可以直接让 Codex、Antigravity、WorkBuddy 或 Claude 帮你跑筛选、查结果、导出给剪辑软件。点「一键接入」会写入对应的配置文件（原文件会先备份成 .bak），然后重启那个应用即可。', 'Once connected, ask Codex, Antigravity, WorkBuddy or Claude to sift folders, query results and export for your editor. "Connect" writes the agent\'s config file (backing it up as .bak first); then restart that app.'],
  connect: ['一键接入', 'Connect'], reconnect: ['重新写入', 'Write again'], copy: ['复制配置', 'Copy config'], copyCmd: ['复制命令', 'Copy command'],
  connected: ['已接入', 'Connected'], notConnected: ['未接入', 'Not connected'], notFound: ['没检测到这个应用', 'App not detected'], manual: ['手动添加', 'Add manually'],
  copiedCfg: ['已复制', 'Copied'], wrote: ['已写入，重启这个应用后生效', 'Written; restart the app to use it'],
  agentTryTitle: ['接好以后可以这样说', 'Then try asking'],
  agentTry: ['用 Sift 的拍摄现场筛片模板，轻度模式，先试 10 条 D:\\素材\\0813，告诉我哪些失焦。|用 Sift 给 D:\\HeyGen导出 跑数字人视频质检，把口型不同步或和脚本不一致的列出来。|把 sift-talking-head.csv 里每组最好的一条导出成 Premiere XML。', 'Run Sift\'s on-set check on D:\\Footage\\0813 at lite depth, 10 clips first, and tell me which are out of focus.|Run the AI avatar QA template on my HeyGen exports and list videos with lip-sync problems or script mismatches.|Export the best take of each group in sift-talking-head.csv as a Premiere XML.'],
  step1: ['选一个场景', 'Pick a scenario'], step2: ['选素材文件夹', 'Choose footage'], step3: ['开始', 'Run'],
  footage: ['素材文件夹', 'Footage folder'], csv: ['结果表格', 'Results table'],
  chooseFolder: ['选择文件夹', 'Choose folder'], change: ['更改', 'Change'],
  noFolder: ['还没有选择', 'Nothing chosen yet'], autoCsv: ['选好文件夹后自动放在里面', 'Saved inside the folder you choose'],
  csvExists: ['这个表格已有记录，会接着处理没做过的素材。', 'This table already has results; only new clips will be processed.'],
  csvNew: ['会新建这个表格，每处理完一条就写入一行。', 'A new table is created and each clip is saved as soon as it is done.'],
  trial: ['先试 10 条', 'Try 10 clips first'], trialHint: ['看看标签准不准，再跑全部', 'Check the labels before running everything'],
  whisper: ['语音转写', 'Transcribe speech'], whisperOn: ['在本机转写有人声的片段', 'Transcribes clips with speech on this computer'],
  whisperOff: ['需要另外安装 faster-whisper', 'Needs faster-whisper installed'],
  advanced: ['更多设置', 'More settings'], key: ['Gemini API Key（留空则读取 .env）', 'Gemini API key (blank uses .env)'],
  parallel: ['同时请求数', 'Parallel requests'], labels: ['标签语言', 'Label language'], ffmpegDir: ['FFmpeg 文件夹', 'FFmpeg folder'],
  model: ['模型', 'Model'], start: ['开始筛选', 'Start sifting'], startTrial: ['试跑 10 条', 'Try 10 clips'], stop: ['停止', 'Stop'],
  stopping: ['正在停止…', 'Stopping…'],
  cloud: ['低分辨率代理会发给 Gemini 判断，原片不会上传。', 'A low-resolution proxy is sent to Gemini; originals never leave this computer.'],
  progress: ['进度', 'Progress'], flagged: ['需要注意', 'Flagged'], review: ['待复核', 'To review'], skipped: ['已做过', 'Already done'], errors: ['出错', 'Errors'],
  idleCaption: ['开始后，每条素材会在这里从一粒尘沉淀成一个点。', 'Once you start, each clip settles here from a speck of dust into a dot.'],
  scanning: ['正在扫描文件夹…', 'Scanning the folder…'], nothingNew: ['没有需要处理的新素材。', 'No new clips to process.'],
  legDone: ['已完成', 'Done'], legFlag: ['需要注意', 'Flagged'], legReview: ['待复核', 'To review'], legWait: ['等待中', 'Waiting'], legErr: ['出错', 'Error'],
  seeResults: ['查看结果', 'See results'], log: ['运行记录', 'Run log'],
  st_idle: ['准备好了', 'Ready'], st_running: ['正在筛选', 'Sifting'], st_done: ['完成', 'Finished'], st_stopped: ['已停止，结果已保存', 'Stopped; results are saved'], st_error: ['有素材出错，详情见下方', 'Some clips failed; see below'],
  left: ['剩余约', 'About'], leftEnd: ['', 'left'], perClip: ['每条', 'per clip'],
  stage_queue: ['排队中', 'Queued'], stage_probe: ['读取信息', 'Reading'], stage_encode: ['生成代理', 'Making proxy'], stage_upload: ['上传中', 'Uploading'],
  stage_analyze: ['Gemini 判断中', 'Gemini is deciding'], stage_timeline: ['逐段判断', 'Checking segments'], stage_split: ['拆分音画', 'Splitting tracks'], stage_transcribe: ['本地转写', 'Transcribing'],
  groupCheck: ['检查', 'Check'], groupOrganize: ['整理', 'Organize'], questions: ['题', 'questions'], timelineBadge: ['分段', 'timeline'],
  showQuestions: ['会问哪些问题', 'See the questions'], hideQuestions: ['收起问题', 'Hide questions'], copyTpl: ['复制成我的模板', 'Make my own copy'], openTpl: ['打开我的模板文件夹', 'Open my templates'],
  tplCopied: ['已复制，正在用文本编辑器打开。改完回到这里刷新页面。', 'Copied and opened in your editor. Refresh this page after editing.'],
  search: ['搜索文件名、标签或台词', 'Search names, labels or speech'], openCsv: ['打开表格…', 'Open table…'],
  f_all: ['全部', 'All'], f_review: ['待复核', 'To review'], f_flagged: ['需要注意', 'Flagged'], f_highlight: ['精华', 'Highlights'], f_speech: ['有人声', 'Speech'], f_broll: ['空镜', 'B-roll'], f_junk: ['废片', 'Unusable'],
  startReview: ['开始复核', 'Start review'], noReview: ['没有待复核', 'Nothing to review'],
  libEmptyTitle: ['还没有打开结果表格', 'No results open'], libEmpty: ['跑完一次筛选，或者打开之前生成的表格。', 'Run a sift, or open a table you made before.'],
  noMatch: ['没有符合条件的素材', 'No clips match'], noMatchHint: ['换个关键词或筛选条件试试。', 'Try another keyword or filter.'],
  shown: ['显示', 'Showing'], of: ['/', 'of'], clips: ['条', 'clips'],
  copyOut: ['复制这些素材到…', 'Copy these clips to…'], exportOut: ['导出为新表格…', 'Export as new table…'], openSheet: ['用表格软件打开', 'Open in spreadsheet app'],
  copied: ['已复制', 'Copied'], exported: ['已导出', 'Exported'],
  reveal: ['在文件夹中显示', 'Show in folder'], removeOne: ['从记录中移除', 'Remove from list'], removeShown: ['移除显示的这些记录', 'Remove these from list'],
  removeAsk: ['从表格里移除这 {n} 条记录？视频文件不会被删除，下次扫描同一个文件夹时会重新分析。', 'Remove {n} entries from the table? Video files are not deleted; they will be analysed again next time you scan the folder.'],
  removed: ['已移除', 'Removed'],
  aiSearch: ['AI 找', 'AI search'], askThese: ['问这些素材', 'Ask these clips'],
  searchPh: ['搜素材：输入关键词，或者直接描述你要的画面，按回车让 AI 找', 'Search: type keywords, or describe the shot and press Enter for AI search'],
  tryAI: ['关键词没搜到。按回车，让 AI 理解这句话来找。', 'No keyword match. Press Enter to let AI search by meaning.'],
  howtoTitle: ['怎么搜？三种用法和例子', 'How to search: three ways, with examples'],
  examplesLabel: ['AI 找可以直接这样说：', 'Try asking AI search:'], exampleTip: ['点一下直接搜', 'Click to search'], examples: ['有人在笑的镜头|适合做开头的空镜|有说话的近景|有没有拍到车牌', 'People laughing|Establishing shot for an opening|Close-up with someone talking|Is a licence plate visible'],
  smartFound: ['按「{q}」找到 {n} 条，最相关的在前', '{n} matches for "{q}", best first'], clearSmart: ['清除', 'Clear'],
  smartWorking: ['正在找「{q}」…', 'Searching for "{q}"…'], askBtn: ['对这些素材提问…', 'Ask about these clips…'],
  askPrompt: ['想问这些素材什么？例如：画面里有没有出现手机屏幕', 'What do you want to ask? e.g. Is a phone screen visible?'],
  askConfirm: ['Gemini 会重新看这 {n} 条视频来回答，可能要几分钟，也会用掉更多额度。继续吗？', 'Gemini will watch these {n} clips again. This can take minutes and uses more quota. Continue?'],
  askRunning: ['正在提问「{q}」：{done}/{total}', 'Asking "{q}": {done}/{total}'], askDone: ['「{q}」：{n} 条回答是', '"{q}": {n} said yes'],
  askErrors: ['，{n} 条出错', ', {n} failed'], askStop: ['停止', 'Stop'], asked: ['提问记录', 'Questions asked'],
  no_key: ['还没有 Gemini API Key，请先在「开始」页填写并记住。', 'No Gemini API key yet. Add it on the Run page.'],
  ffmpeg_missing: ['找不到 FFmpeg。', 'FFmpeg not found.'], question_missing: ['请输入问题。', 'Type a question.'],
  busy: ['有任务正在进行，等它结束再试。', 'A task is running; try again when it finishes.'], nothing_selected: ['没有可提问的素材。', 'No clips to ask about.'], close: ['关闭', 'Close'], confirm: ['确认这条', 'Confirm'], saved: ['已写回表格', 'Saved to the table'],
  confirmNext: ['确认，下一条', 'Confirm and next'], skip: ['跳过', 'Skip'], exitReview: ['退出复核', 'Leave review'],
  reviewDone: ['复核完了', 'Review finished'], keysHint: ['数字键选答案，回车确认，→ 跳过', 'Number keys choose, Enter confirms, → skips'],
  yes: ['是', 'Yes'], no: ['否', 'No'], lowConf: ['把握不大', 'Low confidence'], transcript: ['转写', 'Transcript'], note: ['备注', 'Note'],
  notice: ['提示', 'Notice'], keyMissingTitle: ['还没有 Gemini API Key', 'Gemini API key missing'],
  keyMissing: ['到 Google AI Studio 免费申请一个 Key，填到「更多设置」，或写进 Sift 文件夹里的 <code>.env</code>：<code>GEMINI_API_KEY=你的key</code>', 'Get a free key from Google AI Studio and paste it under More settings, or put <code>GEMINI_API_KEY=your-key</code> in the <code>.env</code> file in the Sift folder.'],
  ffMissingTitle: ['找不到 FFmpeg', 'FFmpeg not found'],
  ffMissing: ['Sift 用 FFmpeg 读取视频。Windows 可运行 <code>winget install ffmpeg</code>，macOS 可运行 <code>brew install ffmpeg</code>；也可以在「更多设置」里指定 FFmpeg 所在的文件夹。', 'Sift reads video with FFmpeg. On Windows run <code>winget install ffmpeg</code>, on macOS <code>brew install ffmpeg</code>, or point to its folder under More settings.'],
  missing_input: ['先选择素材文件夹。', 'Choose a footage folder first.'], busy: ['已经有任务在运行。', 'A run is already in progress.'],
  csv_missing: ['找不到这个表格。', 'That table could not be found.'], busy_csv: ['这个表格正在写入，等任务结束再复核。', 'This table is being written; review after the run finishes.'],
  offline: ['本地工作台已关闭，请重新运行启动器。', 'The local workspace has stopped. Run the launcher again.'],
  poweredBy: ['由 Gemini Decisions 判断', 'Decisions by Gemini'], untitled: ['结果', 'Results'],
  d_lite: ['轻度', 'Lite'], d_standard: ['标准', 'Standard'], d_deep: ['深度', 'Deep'],
  dh_lite: ['只问最关键的几道题，用更低清的代理。最快、最省额度，适合先过一遍大量素材。', 'Only the key questions on a lower-resolution proxy. Fastest and cheapest; good for a first pass over a lot of footage.'],
  dh_standard: ['问完整的问题清单。大多数时候用这一档。', 'The full question list. Right for most runs.'],
  speedPreview: ['有匹配的 DJI LRF 时，从相机预览生成代理，可节省读取和解码原片的时间。', 'When a matching DJI LRF is available, Sift builds the proxy from the camera preview to save read and decode time.'],
  speedTimeline: ['从原片生成代理，目标每 {s} 秒检查一段。长片会产生多次请求；遇到每分钟预算限制时会等待。', 'Sift builds a proxy from the original and aims to check one segment every {s} seconds. Longer clips need multiple requests and may wait for the per-minute budget.'],
  m_folder: ['素材文件夹', 'Source folder'], m_location: ['拍摄地点', 'Recorded place'],
  batchNote: ['本批拍摄备注（可选）', 'Batch note (optional)'],
  dh_deep: ['逐段判断，标出可用区间和精华段，给同一段的多条 take 分组并挑出最好的一条；装了 Whisper 会转写。请求数会明显增加。', 'Checks every segment, marks usable and highlight ranges, groups repeated takes and picks the best; transcribes if Whisper is installed. Uses many more requests.'],
  readsScript: ['对照脚本或提示词', 'Checks script or prompt'], groupsTakes: ['自动 take 分组', 'Groups takes'],
  f_best_take: ['每组最好的一条', 'Best takes'], f_portrait: ['竖屏', 'Portrait'], f_landscape: ['横屏', 'Landscape'], f_log: ['Log 灰片', 'Log'], f_duplicate: ['重复', 'Duplicates'],
  best: ['最佳', 'Best'], usable: ['可用', 'Usable'], highlight: ['精华', 'Highlight'], take: ['Take 组', 'Take group'],
  rating: ['评分', 'Rating'], status: ['状态', 'Status'], usedIn: ['用在', 'Used in'], notes: ['备注', 'Notes'], save: ['保存', 'Save'],
  statusOpts: ['未处理,待剪,已选用,已用于成片,不用,已打码', 'New,To edit,Selected,Used,Rejected,Blurred'],
  usedInPh: ['成片或项目名', 'Edit or project'], toResolve: ['导出到 DaVinci Resolve', 'Export for DaVinci Resolve'], toPremiere: ['导出到 Premiere', 'Export for Premiere'],
  nleDone: ['已导出，文件夹已打开', 'Exported; folder opened'],
  m_camera: ['机型', 'Camera'], m_fps: ['帧率', 'Frame rate'], m_codec: ['编码', 'Codec'], m_color: ['色彩', 'Color'], m_card: ['卡 / 批次', 'Card'], m_tc: ['时间码', 'Timecode'], m_gps: ['位置', 'Location'], m_script: ['对照文件', 'Script file'], m_dup: ['重复于', 'Duplicate of'], m_depth: ['分析档位', 'Depth'],
};
let lang = (localStorage.getItem('sift-lang') ?? ((navigator.languages || [navigator.language]).some(l => l.startsWith('zh')) ? 'zh' : 'en'));
const L = () => lang === 'zh' ? 0 : 1;
const t = k => (W[k] ? W[k][L()] : k);
const tx = v => Array.isArray(v) ? v[L()] : (v && typeof v === 'object') ? (v[lang] || v.en || v.zh || '') : (v ?? '');

const S = {
  profiles: [], profile: localStorage.getItem('sift-profile') || 'privacy', showQ: false, depth: localStorage.getItem('sift-depth') || 'standard',
  input: '', output: '', ffmpeg: '', health: {}, state: { status: 'idle', counts: {}, files: [], done: [], errors: [], log: [] },
  stopPending: false, lib: null, filter: 'all', query: '', active: null, review: null, view: 'run',
};

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'class') n.className = v; else if (k === 'text') n.textContent = v; else if (k === 'html') n.innerHTML = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v); else n.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) n.append(c.nodeType ? c : document.createTextNode(c));
  return n;
}
async function api(path, body) {
  let res;
  try { res = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }); }
  catch { throw Error(t('offline')); }
  if (!res.ok) throw Error(t('offline'));
  const data = await res.json();
  if (data.error) throw Error(W[data.error] ? t(data.error) : data.error);
  return data;
}
function toast(msg) { const n = $('toast'); n.textContent = msg; n.classList.add('show'); clearTimeout(toast.h); toast.h = setTimeout(() => n.classList.remove('show'), 2600); }
function dialog(title, html) { $('dlgTitle').textContent = title; $('dlgBody').innerHTML = `<p>${html}</p>`; $('dlg' + 'Close').focus(); $('dialog').showModal(); }
const guard = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message); } };
const fmtDur = s => { if (s == null) return ''; s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return h ? `${h}:${String(m).padStart(2, '0')}:${String(x).padStart(2, '0')}` : `${m}:${String(x).padStart(2, '0')}`; };
const fmtWait = s => { if (!isFinite(s) || s <= 0) return ''; if (s < 90) return `${Math.round(s)} ${lang === 'zh' ? '秒' : 's'}`; if (s < 5400) return `${Math.round(s / 60)} ${lang === 'zh' ? '分钟' : 'min'}`; return `${(s / 3600).toFixed(1)} ${lang === 'zh' ? '小时' : 'h'}`; };

/* ------------------------------------------------ chrome */
function translate() {
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  document.querySelectorAll('[data-t]').forEach(n => n.textContent = t(n.dataset.t));
  $('lang').textContent = lang === 'zh' ? 'EN' : '中文';
  $('query').placeholder = t('search');
  renderTemplates(); renderPaths(); renderHealth(); paint(); renderLibrary(); renderAgents(); if (S.review) renderReview();
}
function setView(v) {
  if (v === 'run') v = 'lib';
  S.view = v;
  $('page').hidden = v !== 'lib'; $('view-lib').hidden = v !== 'lib'; $('view-review').hidden = v !== 'review'; $('view-agents').hidden = v !== 'agents';
  $('tab-lib').setAttribute('aria-selected', v === 'lib' || v === 'review'); $('tab-agents').setAttribute('aria-selected', v === 'agents');
  if (v === 'lib') requestAnimationFrame(resizeField);
}
function renderKeyUI() {
  const h = S.health || {}, has = !!h.key;
  const line = $('keyLine'); line.className = 'keyline' + (has ? '' : ' bad');
  line.replaceChildren(el('span', { text: has ? t('keyLineOk') : t('keyLineNone') }), el('button', { type: 'button', text: has ? t('change') : t('setUp'), onclick: () => openSettings() }));
  const card = $('keyCard'); card.hidden = has;
  if (!has) card.replaceChildren(el('div', { class: 'grow' }, el('h4', { text: t('cardTitle') }), el('p', { text: t('cardText') })),
    el('button', { class: 'btn primary', type: 'button', text: t('setUp'), onclick: () => openSettings() }));
  const ks = $('keyState'); ks.className = 'set-state ' + (has ? 'ok' : 'bad');
  ks.textContent = has ? (h.key_tail ? fill('stSaved', { tail: h.key_tail }) : t('stSavedPlain')) : t('stNone');
  $('removeKey').hidden = !has;
  $('keyPrivacy').textContent = fill('keyPrivacyText', { file: h.key_file || '~/.thinkdust-sift/.env' });
  const fs = $('ffState'); fs.className = 'set-state ' + (h.ffmpeg ? 'ok' : 'bad'); fs.textContent = h.ffmpeg ? t('stOk') : t('stMissing');
  $('ffPath').textContent = h.ffmpeg ? (h.ffmpeg_path || '') : t('ffMissing').replace(/<[^>]+>/g, '');
}
function openSettings(why) {
  $('setWhy').hidden = !why; $('setWhy').textContent = why || ''; $('keyResult').hidden = true; renderKeyUI();
  if (!$('settings').open) $('settings').showModal();
  if (!S.health.key) $('keyInput').focus();
}
function setMode(m) {
  const run = m === 'run'; if ($('page').classList.contains('mode-run') === run) return;
  $('page').classList.toggle('mode-run', run); requestAnimationFrame(resizeField);
  if (run) scrollTo({ top: 0, behavior: 'smooth' });
}
function openDrawer() { setView('lib'); $('side').scrollIntoView({ behavior: 'smooth', block: 'start' }); }
function closeDrawer() { }
function renderHealth() {
  const h = S.health; renderKeyUI();
  $('chkKey').className = 'check ' + (h.key ? 'ok' : 'bad');
  $('chkFfmpeg').className = 'check ' + (h.ffmpeg ? 'ok' : 'bad');
  $('whisper').disabled = !h.whisper; if (!h.whisper) $('whisper').checked = false;
  $('whisperHint').textContent = h.whisper ? t('whisperOn') : t('whisperOff');
  $('version').textContent = h.version ? 'v' + h.version : '';
}

/* ------------------------------------------------ step 1: templates */
function currentProfile() { return S.profiles.find(p => p.id === S.profile) || S.profiles[0]; }
function renderTemplates() {
  if (!S.profiles.length) return;
  const box = $('templates'); box.replaceChildren();
  $('tplCount').textContent = S.profiles.length + (lang === 'zh' ? ' 个' : '');
  for (const g of ['check', 'organize']) {
    const items = S.profiles.filter(p => (p.group || 'organize') === g || (g === 'organize' && !['check', 'organize'].includes(p.group)));
    if (!items.length) continue;
    box.append(el('div', { class: 'group-name', text: t(g === 'check' ? 'groupCheck' : 'groupOrganize') }));
    const list = el('div', { class: 'templates', role: 'radiogroup' });
    for (const p of items) {
      list.append(el('button', {
        class: 'tpl', type: 'button', role: 'radio', 'aria-checked': String(p.id === S.profile),
        onclick: () => { S.profile = p.id; localStorage.setItem('sift-profile', p.id); renderTemplates(); suggestCsv(); setMode('run'); },
      }, el('b', { text: tx(p.name) }), el('span', { class: 'meta', text: `${activeCount(p)} ${t('questions')}${p.timeline ? ', ' + t('timelineBadge') : ''}` })));
    }
    box.append(list);
  }
  const p = currentProfile(); const d = $('tplDetail'); d.replaceChildren();
  const actions = el('div', { class: 'tpl-actions' },
    el('button', { class: 'btn ghost', type: 'button', text: t('copyTpl'), onclick: guard(async () => { await api('new_profile', { from: p.id }); toast(t('tplCopied')); }) }),
    el('button', { class: 'btn ghost', type: 'button', text: t('openTpl'), onclick: guard(() => api('open_profiles', {})) }));
  const badges = [p.context && t('readsScript'), p.takes && t('groupsTakes')].filter(Boolean);
  d.append(...[el('p', { class: 'tpl-desc', text: tx(p.description) }),
    badges.length ? el('div', { class: 'badges' }, badges.map(b => el('span', { class: 'badge', text: b }))) : null,
    el('div', { class: 'tpl-more' }, p.questions.map(q => el('span', { class: 'qchip' + (!asked(q) ? ' off' : q.flag ? ' flag' : ''), title: tx(q.ask), text: tx(q.label) }))), actions].filter(Boolean));
  renderDepth();
}

const RANK = { lite: 0, standard: 1, deep: 2 };
const asked = q => RANK[q.depth || 'standard'] <= RANK[S.depth];
const activeCount = p => p.questions.filter(asked).length;
function renderDepth() {
  const p = currentProfile(); if (!p) return;
  $('depth').replaceChildren(...['lite', 'standard', 'deep'].map((d, i) => el('button', {
    type: 'button', role: 'radio', 'aria-checked': String(S.depth === d),
    onclick: () => { S.depth = d; localStorage.setItem('sift-depth', d); renderTemplates(); paint(); },
  }, el('b', {}, el('span', { class: 'pips' }, [0, 1, 2].map(k => el('i', { class: k <= i ? 'on' : '' }))), t('d_' + d)),
    el('span', { text: `${p.questions.filter(q => RANK[q.depth || 'standard'] <= i).length} ${t('questions')}` }))));
  const segment = S.depth === 'lite' ? 0 : p.timeline || (S.depth === 'deep' ? 15 : 0);
  $('depthHint').textContent = t('dh_' + S.depth) + ' ' + (segment
    ? t('speedTimeline').replace('{s}', segment) : t('speedPreview'));
}

/* ------------------------------------------------ step 2: paths */
function shortPath(p, max = 46) {
  if (p.length <= max) return p;
  const parts = p.split(/[\\/]/); const sep = p.includes('\\') ? '\\' : '/';
  let out = parts.pop();
  while (parts.length && (out.length + parts[parts.length - 1].length + 4) <= max) out = parts.pop() + sep + out;
  return '…' + sep + out;
}
function renderPaths() {
  for (const [id, empty] of [['input', 'noFolder'], ['output', 'autoCsv'], ['ffmpeg', 'noFolder']]) {
    const v = S[id]; $(id).textContent = v ? shortPath(v) : t(empty); $(id).classList.toggle('empty', !v); $(id).title = v || '';
  }
  $('step2').classList.toggle('done', !!S.input);
  $('step1').classList.add('done');
}
async function suggestCsv() {
  if (!S.input) { renderPaths(); return; }
  const auto = !S.output || /[\\/]sift-[a-z0-9-]+\.csv$/i.test(S.output);
  if (auto) { const r = await api('suggest', { input: S.input, profile: S.profile }); S.output = r.path; $('csvHint').textContent = r.exists ? t('csvExists') : t('csvNew'); }
  renderPaths();
}

/* ------------------------------------------------ run + progress */
async function start() {
  if (S.state.running) { await api('stop', {}); S.stopPending = true; paint(); return; }
  if (!S.health.key) return openSettings(t('needKeyRun'));
  S.health = await api('health', { ffmpeg: S.ffmpeg });
  renderHealth();
  if (!S.health.ffmpeg) return dialog(t('ffMissingTitle'), t('ffMissing'));
  if (!S.input) return toast(t('missing_input'));
  field.reset();
  await api('start', { input: S.input, output: S.output, profile: S.profile, ffmpeg: S.ffmpeg, key: $('key').value.trim(),
    model: $('model').value.trim(), concurrency: Number($('concurrency').value) || 2, labels: $('labels').value, depth: S.depth,
    trial: $('trial').checked, whisper: $('whisper').checked, batch_note: $('batchNote').value.trim() });
  await poll();
}
function paint() {
  const st = S.state, c = st.counts || {};
  const running = !!st.running, total = c.total ?? 0, processed = c.processed ?? 0;
  $('bigNumber').replaceChildren(String(processed), el('small', { text: `/ ${total}` }));
  $('tFlagged').textContent = c.flagged || 0; $('tReview').textContent = c.review || 0;
  $('tSkipped').textContent = c.existing || 0; $('tErrors').textContent = c.errors || 0;
  $('tErrBox').classList.toggle('alert', (c.errors || 0) > 0);
  let line = t('st_' + (st.status || 'idle'));
  if (running && c.total === undefined) line = t('scanning');
  else if (running && total === 0) line = t('nothingNew');
  else if (running && processed > 0 && st.elapsed) {
    const per = st.elapsed / processed; const remain = per * (total - processed) / 1;
    line = `${t('st_running')} · ${t('perClip')} ${fmtWait(per)} · ${t('left')} ${fmtWait(remain)} ${t('leftEnd')}`.trim();
  }
  if (S.stopPending && running) line = t('stopping');
  $('statusLine').textContent = line;
  const pill = $('runPill'); pill.hidden = !running; if (running) pill.textContent = fill('runPill', { done: processed, total: total || '…' });
  const btn = $('start');
  btn.textContent = running ? (S.stopPending ? t('stopping') : t('stop')) : ($('trial').checked ? t('startTrial') : t('start'));
  btn.classList.toggle('primary', !running); btn.disabled = S.stopPending && running;
  document.querySelectorAll('#step1 button, #step2 button, #step3 input, #step3 select, #depth button').forEach(n => { if (n.id !== 'start') n.disabled = running || (n.id === 'whisper' && !S.health.whisper); });
  $('jobs').replaceChildren(...(st.files || []).map(f => {
    const pct = f.fraction == null ? null : Math.round(f.fraction * 100);
    return el('div', { class: 'job' }, el('span', { class: 'name', text: f.name, title: f.path }),
      el('span', { class: 'stage', text: t('stage_' + f.stage) + (pct == null ? '' : ` ${pct}%`) }),
      el('span', { class: 'track' + (pct == null ? ' indeterminate' : '') }, el('i', { style: pct == null ? '' : `width:${pct}%` })));
  }));
  $('errors').replaceChildren(...(st.errors || []).slice(-6).map(e => el('div', { text: `${e.name} · ${e.message}` })));
  $('log').textContent = (st.log || []).join('\n');
  const finished = !running && ['done', 'stopped', 'error'].includes(st.status) && (c.added || 0) > 0;
  $('doneActions').hidden = !finished;
  $('gotoReview').hidden = !(c.review > 0); $('gotoReview').textContent = `${t('startReview')} (${c.review || 0})`;
  $('fieldCaption').textContent = (st.status === 'idle' || (!running && !total)) ? t('idleCaption') : '';
  field.update(st);
  renderLegend();
}
function renderLegend() {
  const ink = '#0B0B0C';
  const icons = {
    legDone: `<svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5" fill="${ink}"/></svg>`,
    legFlag: `<svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="3.6" fill="${ink}"/><circle cx="7" cy="7" r="6" fill="none" stroke="${ink}" stroke-width="1.3"/></svg>`,
    legReview: `<svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.5" fill="none" stroke="${ink}" stroke-width="1.5"/></svg>`,
    legWait: `<svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="1.6" fill="#A9A9AE"/></svg>`,
    legErr: `<svg viewBox="0 0 14 14"><path d="M4 4l6 6M10 4l-6 6" stroke="#B3261E" stroke-width="1.6"/></svg>`,
  };
  $('legend').replaceChildren(...Object.entries(icons).map(([k, svg]) => el('span', { html: svg + `<span>${t(k)}</span>` })));
}
async function poll() {
  try {
    const was = S.state.running; S.state = await api('state'); if (!S.state.running) S.stopPending = false; paint();
    if (was && !S.state.running && S.output) { loadLibrary().catch(() => { }); }
  } catch { $('statusLine').textContent = t('offline'); }
}

/* ------------------------------------------------ the sieve field */
const field = (() => {
  const canvas = $('field'), ctx = canvas.getContext('2d');
  let w = 0, h = 0, dpr = 1, items = [], total = 0, lastDone = 0;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const rand = (i, s) => { const x = Math.sin(i * 127.1 + s * 311.7) * 43758.5453; return x - Math.floor(x); };
  function resize() { const r = canvas.getBoundingClientRect(); dpr = devicePixelRatio || 1; w = r.width; h = r.height; canvas.width = w * dpr; canvas.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); }
  function layout(n) {
    const count = Math.max(n, 1); let cell = Math.sqrt(w * h / count);
    cell = Math.max(5, Math.min(44, cell)); let cols = Math.max(1, Math.floor(w / cell)); let rows = Math.ceil(count / cols);
    while (rows * cell > h && cell > 5) { cell -= 1; cols = Math.max(1, Math.floor(w / cell)); rows = Math.ceil(count / cols); }
    const ox = (w - cols * cell) / 2 + cell / 2, oy = (h - rows * cell) / 2 + cell / 2;
    return i => ({ x: ox + (i % cols) * cell, y: oy + Math.floor(i / cols) * cell, cell });
  }
  function reset() { items = []; total = 0; lastDone = 0; }
  function update(st) {
    const c = st.counts || {}; const n = c.total || 0;
    if (n !== total) { total = n; items = Array.from({ length: n }, () => ({ s: 'wait', t: 0 })); lastDone = 0; }
    const done = st.done || [];
    for (let i = lastDone; i < done.length && i < items.length; i++) {
      const d = done[i]; items[i] = { s: !d.ok ? 'err' : d.flags ? 'flag' : d.review ? 'review' : 'done', t: performance.now() };
    }
    lastDone = Math.min(done.length, items.length);
    const active = (st.files || []).length;
    for (let i = lastDone; i < items.length; i++) items[i].s = i < lastDone + active ? 'active' : 'wait';
  }
  function idle(now) {
    // the ThinkDust mark at rest: a solid half that dissolves into dust
    const cell = 17, cols = Math.ceil(w / cell) + 1, rows = Math.ceil(h / cell) + 1, n = cols * rows;
    for (let i = 0; i < n; i++) {
      const p = { x: (i % cols) * cell + (Math.floor(i / cols) % 2 ? cell / 2 : 0), y: Math.floor(i / cols) * cell + cell / 2, cell }, f = p.x / w; const jitter = (rand(i, 1) - .5) * .25;
      const solid = 1 - Math.min(1, Math.max(0, (f - .28 + jitter) * 1.8));
      const breathe = reduce ? 0 : Math.sin(now / 1400 + i * .7) * .06;
      const r = p.cell * (.08 + .34 * Math.pow(solid, 1.6)) * (1 + breathe);
      if (r < .4) continue;
      ctx.fillStyle = solid > .5 ? '#0B0B0C' : `rgba(11,11,12,${.25 + solid * .7})`;
      ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, Math.PI * 2); ctx.fill();
    }
  }
  function frame(now) {
    if (!w) resize();
    ctx.clearRect(0, 0, w, h);
    if (!items.length) { idle(now); } else {
      const pos = layout(items.length);
      items.forEach((it, i) => {
        const p = pos(i), k = reduce ? 1 : Math.min(1, (now - it.t) / 520), ease = 1 - Math.pow(1 - k, 3);
        const R = p.cell * .38, dust = p.cell * .07;
        ctx.save();
        if (it.s === 'wait') { ctx.fillStyle = '#A9A9AE'; ctx.beginPath(); ctx.arc(p.x + (rand(i, 2) - .5) * p.cell * .3, p.y + (rand(i, 3) - .5) * p.cell * .3, Math.max(.8, dust), 0, 7); ctx.fill(); }
        else if (it.s === 'active') {
          const pulse = reduce ? .5 : (Math.sin(now / 260 + i) + 1) / 2;
          ctx.strokeStyle = '#0B0B0C'; ctx.lineWidth = Math.max(1, p.cell * .05); ctx.globalAlpha = .35 + pulse * .5;
          ctx.beginPath(); ctx.arc(p.x, p.y, R * (.55 + pulse * .25), 0, 7); ctx.stroke();
        } else if (it.s === 'err') {
          ctx.strokeStyle = '#B3261E'; ctx.lineWidth = Math.max(1.2, p.cell * .06); const a = R * .6;
          ctx.beginPath(); ctx.moveTo(p.x - a, p.y - a); ctx.lineTo(p.x + a, p.y + a); ctx.moveTo(p.x + a, p.y - a); ctx.lineTo(p.x - a, p.y + a); ctx.stroke();
        } else {
          const r = dust + (R - dust) * ease;
          if (it.s === 'review') { ctx.strokeStyle = '#0B0B0C'; ctx.lineWidth = Math.max(1.1, p.cell * .055); ctx.beginPath(); ctx.arc(p.x, p.y, r * .86, 0, 7); ctx.stroke(); }
          else {
            ctx.fillStyle = '#0B0B0C'; ctx.beginPath(); ctx.arc(p.x, p.y, it.s === 'flag' ? r * .66 : r, 0, 7); ctx.fill();
            if (it.s === 'flag') { ctx.strokeStyle = '#0B0B0C'; ctx.lineWidth = Math.max(1, p.cell * .045); ctx.beginPath(); ctx.arc(p.x, p.y, r * 1.12, 0, 7); ctx.stroke(); }
          }
        }
        ctx.restore();
      });
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return { update, reset, resize };
})();
const resizeField = () => field.resize();
addEventListener('resize', resizeField);

/* ------------------------------------------------ library */
async function loadLibrary() {
  if (!S.output) return;
  S.lib = await api('library', { output: S.output, query: S.only ? '' : S.query, filter: S.filter, only: S.only ? S.only.map(m => m[0]) : null });
  try { localStorage.setItem('sift.lastCsv', S.lib.csv); } catch { }
  renderSmartBar();
  if (S.active && !S.lib.rows.find(r => r.id === S.active)) S.active = null;
  renderLibrary();
}
function questionOf(qid) { return S.lib?.profile?.questions.find(q => q.id === qid); }
function answerText(q, a) {
  if (!q) return a.value;
  if (q.type === 'yes_no') return a.yes ? t('yes') : t('no');
  if (q.type === 'choice') { const o = q.options.find(o => o.id === a.option); return o ? tx(o.label) : a.value; }
  return Number(a.score).toFixed(1);
}
function scoreDots(score) {
  if (score == null) return null;
  const n = Math.round(score);
  return el('span', { class: 'dots', title: score.toFixed(1), 'aria-label': `${score.toFixed(1)} / 5` }, [1, 2, 3, 4, 5].map(i => el('i', { class: i <= n ? 'on' : '' })));
}
function thumbUrl(r) { return `thumb?id=${r.id}&csv=${encodeURIComponent(S.lib.csv)}`; }
function renderLibrary() {
  const lib = S.lib;
  $('libCount').textContent = lib ? lib.total : '';
  const review = lib?.counts?.review || 0;
  $('startReview').textContent = review ? `${t('startReview')} (${review})` : t('noReview');
  $('startReview').disabled = !review;
  if (!lib) {
    $('libTitle').textContent = t('viewFind'); $('libSub').textContent = '';
    $('filters').replaceChildren(); $('libToolbar').hidden = true; $('detail').hidden = true; $('lib').classList.remove('open');
    $('cards').replaceChildren(el('div', { class: 'empty', style: 'grid-column:1/-1' }, el('h3', { text: t('libEmptyTitle') }), el('p', { text: t('libEmpty') }), el('p', { text: t('openFirst') })));
    return;
  }
  $('libTitle').textContent = lib.profile ? tx(lib.profile.name) : t('untitled');
  $('libSub').textContent = lib.csv;
  const extra = ['best_take', 'portrait', 'landscape', 'log', 'duplicate'].filter(f => lib.counts[f] && lib.counts[f] < lib.total || S.filter === f);
  $('filters').replaceChildren(...['all', 'review', 'flagged', 'highlight', 'speech', 'broll', 'junk', ...extra].map(f =>
    el('button', { class: 'chip', type: 'button', 'aria-pressed': String(S.filter === f), disabled: f !== 'all' && !lib.counts[f],
      onclick: guard(async () => { S.filter = f; await loadLibrary(); }) }, t('f_' + f), el('b', { text: lib.counts[f] || 0 }))));
  $('libToolbar').hidden = !lib.rows.length;
  $('shownCount').textContent = `${t('shown')} ${lib.shown} ${t('of')} ${lib.total} ${t('clips')}`;
  if (!lib.rows.length) {
    $('cards').replaceChildren(el('div', { class: 'empty', style: 'grid-column:1/-1' }, el('h3', { text: t('noMatch') }), el('p', { text: S.query && !S.only ? t('tryAI') : t('noMatchHint') })));
  } else {
    $('cards').replaceChildren(...lib.rows.map(r => {
      const choice = r.answers.filter(a => questionOf(a.id)?.type === 'choice').slice(0, 2).map(a => answerText(questionOf(a.id), a)).join(' / ');
      const img = r.thumb ? el('img', { src: thumbUrl(r), alt: '', loading: 'lazy' }) : el('div', { class: 'ph', html: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/></svg>' });
      const card = el('button', { class: 'card' + (S.active === r.id ? ' active' : ''), type: 'button', onclick: () => { S.active = r.id; renderLibrary(); } },
        el('div', { class: 'thumb' }, img, el('span', { class: 'dur', text: fmtDur(r.duration) }),
          el('span', { class: 'marks' }, r.flags.length ? el('span', { class: 'flagpill', text: r.flags.length > 1 ? `${r.flags[0]} +${r.flags.length - 1}` : r.flags[0] }) : null,
            r.review.length ? el('span', { class: 'reviewpill', text: t('review') }) : null,
            r.best_take ? el('span', { class: 'bestpill', text: t('best') }) : null),
          ['竖屏', 'Portrait'].includes(r.meta?.orientation) ? el('span', { class: 'orient', title: r.meta.orientation, html: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="4.5" y="1.5" width="7" height="13" rx="1.5"/></svg>' }) : null),
        el('div', { class: 'title', text: r.name, title: r.path }),
        S.only ? el('div', { class: 'relevance', text: `${Math.round((S.only.find(m => m[0] === r.id)?.[1] || 0) * 100)}%` }) : null,
        el('div', { class: 'sub', text: r.folder, title: r.folder }),
        el('div', { class: 'sub' }, scoreDots(r.score), el('span', { class: 'tag', text: r.summary || choice || r.note || r.date })));
      if (!r.frames?.length) return card;
      const strip = el('div', { class: 'frame-strip' }, r.frames.map(frame =>
        el('button', { type: 'button', title: fmtDur(frame.at), 'aria-label': r.name + ' ' + fmtDur(frame.at), onclick: () => {
          S.active = r.id; renderLibrary();
          const player = $('detail').querySelector('video');
          const play = () => { player.currentTime = frame.at; player.play().catch(() => {}); };
          if (player.readyState) play(); else player.addEventListener('loadedmetadata', play, { once: true });
        } }, el('img', { loading: 'lazy', alt: '', src: thumbUrl(r) + '&frame=' + frame.index }), fmtDur(frame.at))));
      return el('div', { class: 'clip-frames' }, card, strip);
    }));
  }
  renderDetail();
}
function timeline(r, video) {
  if (!r.duration || (!r.times.length && !r.usable?.length && !r.highlight?.length)) return null;
  const lanes = {};
  const full = (x) => x.start <= 0.5 && x.end >= r.duration - 0.5;
  if (r.highlight?.length) lanes.__h = { label: W.highlight, ranges: r.highlight };
  if (r.usable?.length && !(r.usable.length === 1 && full(r.usable[0]))) lanes.__u = { label: W.usable, ranges: r.usable, cls: 'ok' };
  for (const x of r.times) (lanes[x.q] ||= { label: x.label, ranges: [] }).ranges.push(x);
  return el('div', { class: 'timeline' }, Object.values(lanes).map(l => el('div', { class: 'lane' }, el('span', { class: 'name', text: tx(l.label) }),
    el('div', { class: 'rail' }, l.ranges.map(x => el('button', { type: 'button', title: `${fmtDur(x.start)}–${fmtDur(x.end)}`, 'aria-label': `${tx(l.label)} ${fmtDur(x.start)}`,
      style: `left:${x.start / r.duration * 100}%;width:${Math.max(.6, (x.end - x.start) / r.duration * 100)}%`,
      class: l.cls || '', onclick: () => { video.currentTime = x.start; video.play().catch(() => { }); } }))))));
}
function answerRows(r, editable, picks) {
  return r.answers.map(a => {
    const q = questionOf(a.id); if (!q) return null;
    const low = r.review.includes(a.id);
    const node = el('div', { class: 'answer' + (low ? ' low' : '') },
      el('div', { class: 'row1' }, el('span', { class: 'q', text: tx(q.label) }), el('span', { class: 'a' + (q.type === 'yes_no' && a.yes ? ' yes' : ''), text: answerText(q, a) })),
      a.conf != null ? el('div', { class: 'conf', title: `${Math.round(a.conf * 100)}%` }, el('i', { style: `width:${Math.round(a.conf * 100)}%` })) : null);
    if (editable && (low || picks.all)) {
      const current = picks[a.id] ?? (q.type === 'choice' ? a.option : q.type === 'yes_no' ? a.yes : Math.round(a.score));
      const opts = q.type === 'choice' ? q.options.map(o => [o.id, tx(o.label)]) : q.type === 'yes_no' ? [[true, t('yes')], [false, t('no')]] : q.levels.map((l, i) => [i + 1, String(i + 1)]);
      node.append(el('div', { class: 'choices' }, opts.map(([v, label], i) => el('button', {
        type: 'button', 'aria-pressed': String(current === v), onclick: () => { picks[a.id] = v; picks.onchange?.(); },
      }, i < 9 && picks.keys === a.id && q.type !== 'score' ? el('span', { class: 'k', text: String(i + 1) }) : null, label))));
    }
    return node;
  });
}
function renderDetail() {
  const r = S.lib?.rows.find(x => x.id === S.active), box = $('detail');
  $('lib').classList.toggle('open', !!r); box.hidden = !r; if (!r) return;
  const video = el('video', { src: `media?id=${r.id}`, controls: true, preload: 'metadata', poster: r.thumb ? thumbUrl(r) : null });
  const picks = { onchange: () => renderDetailAnswers() };
  const answersBox = el('div', { class: 'answers' });
  function renderDetailAnswers() { answersBox.replaceChildren(...answerRows(r, true, picks)); }
  renderDetailAnswers();
  const m = r.meta || {};
  const facts = [fmtDur(r.duration), r.resolution, m.orientation, r.date + (m.shoot_time ? ' ' + m.shoot_time : '')].filter(Boolean).map(x => el('span', { text: x }));
  const metaPairs = [['m_folder', r.folder], ['m_location', m.location_name], ['m_camera', m.camera], ['m_fps', m.fps && `${Number(m.fps).toFixed(2).replace(/\.?0+$/, '')} fps`], ['m_codec', m.video_codec && `${m.video_codec}${m.bitrate_mbps ? ' · ' + m.bitrate_mbps + ' Mbps' : ''}`],
    ['m_color', m.color], ['m_card', m.card], ['m_tc', m.timecode], ['m_gps', m.gps], ['m_script', m.context_file], ['take', r.take_group && `${r.take_group}${r.best_take ? ' · ' + t('best') : ''}`],
    ['m_dup', m.duplicate_of], ['m_depth', m.depth && t('d_' + m.depth)]].filter(([, v]) => v);
  const metaGrid = el('div', { class: 'meta-grid' }, metaPairs.map(([k, v]) => el('span', {}, t(k) + ' ', el('b', { text: v }))));
  const work = { ...r.work };
  const stars = el('span', { class: 'stars' });
  const paintStars = () => stars.replaceChildren(...[1, 2, 3, 4, 5].map(n => el('button', { type: 'button', class: Number(work.rating) >= n ? 'on' : '', 'aria-label': `${n}`, onclick: () => { work.rating = Number(work.rating) === n ? '' : String(n); paintStars(); } })));
  paintStars();
  const opts = t('statusOpts').split(',');
  const status = el('select', { onchange: e => work.status = e.target.value }, ['', ...opts].map(o => { const op = el('option', { value: o, text: o || '—' }); if (o === (work.status || '')) op.selected = true; return op; }));
  if (work.status && !opts.includes(work.status)) status.append(el('option', { value: work.status, text: work.status, selected: true }));
  const usedIn = el('input', { value: work.used_in || '', placeholder: t('usedInPh'), oninput: e => work.used_in = e.target.value });
  const notes = el('textarea', { oninput: e => work.notes = e.target.value }); notes.value = work.notes || '';
  const workflow = el('div', { class: 'workflow' },
    el('div', { class: 'row' }, el('span', { text: t('rating') }), stars), el('div', { class: 'row' }, el('span', { text: t('status') }), status),
    el('div', { class: 'row' }, el('span', { text: t('usedIn') }), usedIn), el('div', { class: 'row' }, el('span', { text: t('notes') }), notes),
    el('div', {}, el('button', { class: 'btn', type: 'button', text: t('save'), onclick: guard(async () => { await api('review', { output: S.lib.csv, edits: { [r.id]: work } }); toast(t('saved')); await loadLibrary(); }) })));
  box.replaceChildren(...[video,
    el('div', { class: 'detail-top' }, el('h3', { text: r.name }), el('button', { class: 'btn ghost', type: 'button', 'aria-label': t('close'), text: '×', onclick: () => { S.active = null; renderLibrary(); } })),
    el('div', { class: 'facts' }, facts, r.flags.map(f => el('span', { text: f }))), metaGrid,
    timeline(r, video), answersBox,
    r.summary ? el('p', { text: r.summary }) : null,
    r.batch_note ? el('p', { text: r.batch_note }) : null,
    r.transcript ? el('div', { class: 'transcript' }, el('b', { text: t('transcript') + ' ' }), r.transcript) : null,
    r.asked?.length ? el('div', { class: 'asked' }, el('b', { text: t('asked') }), r.asked.map(a => el('div', {}, el('span', { text: a.q }), el('b', { text: `${a.yes ? t('yes') : t('no')} ${Math.round(a.p * 100)}%` })))) : null,
    r.note ? el('p', { class: 'hint', text: r.note }) : null,
    el('div', { class: 'detail-actions' },
      r.review.length ? el('button', { class: 'btn primary', type: 'button', text: t('confirm'), onclick: guard(async () => { await saveReview(r, picks); toast(t('saved')); await loadLibrary(); }) }) : null,
      el('button', { class: 'btn', type: 'button', text: t('reveal'), onclick: guard(() => api('reveal', { id: r.id })) }),
      el('button', { class: 'btn ghost', type: 'button', text: t('removeOne'), onclick: () => removeRecords([r.id]) })), workflow].filter(Boolean));
}
async function saveReview(r, picks) {
  const edit = {};
  for (const qid of r.review) {
    const q = questionOf(qid), a = r.answers.find(x => x.id === qid); if (!q || !a) continue;
    edit[qid] = picks[qid] ?? (q.type === 'choice' ? a.option : q.type === 'yes_no' ? a.yes : Math.round(a.score));
  }
  await api('review', { output: S.lib.csv, edits: { [r.id]: edit } });
}

/* ------------------------------------------------ review mode */
async function openReview() {
  S.filter = 'review'; await loadLibrary();
  const queue = S.lib.rows.filter(r => r.review.length);
  if (!queue.length) return toast(t('noReview'));
  S.review = { queue, i: 0, picks: {} }; setView('review'); renderReview();
}
function renderReview() {
  const R = S.review; if (!R) return;
  const r = R.queue[R.i];
  if (!r) { S.review = null; toast(t('reviewDone')); setView('lib'); S.filter = 'all'; loadLibrary(); return; }
  $('rvProgress').replaceChildren(String(R.i + 1), el('small', { text: ` / ${R.queue.length}` }));
  $('rvName').textContent = r.path;
  const v = $('rvVideo'); if (v.dataset.id !== r.id) { v.src = `media?id=${r.id}`; v.dataset.id = r.id; v.poster = r.thumb ? thumbUrl(r) : ''; }
  $('rvTimeline').replaceChildren(...[timeline(r, v)].filter(Boolean));
  R.picks.keys = r.review.find(id => R.picks[id] === undefined) || r.review[r.review.length - 1]; R.picks.onchange = renderReview;
  $('rvQuestions').replaceChildren(...answerRows({ ...r, answers: r.answers.filter(a => r.review.includes(a.id)) }, true, R.picks));
  $('rvKeys').replaceChildren(el('span', { html: lang === 'zh' ? '<kbd>1</kbd>–<kbd>9</kbd> 选答案' : '<kbd>1</kbd>–<kbd>9</kbd> choose' }),
    el('span', { html: lang === 'zh' ? '<kbd>Enter</kbd> 确认' : '<kbd>Enter</kbd> confirm' }), el('span', { html: lang === 'zh' ? '<kbd>→</kbd> 跳过' : '<kbd>→</kbd> skip' }),
    el('span', { html: lang === 'zh' ? '<kbd>空格</kbd> 播放' : '<kbd>Space</kbd> play' }));
}
const reviewNext = guard(async confirm => {
  const R = S.review; const r = R.queue[R.i];
  if (confirm) { await saveReview(r, R.picks); toast(t('saved')); }
  R.i += 1; R.picks = {}; renderReview();
});
addEventListener('keydown', e => {
  if (S.view !== 'review' || !S.review || e.target.matches('input, select, textarea')) return;
  const r = S.review.queue[S.review.i]; if (!r) return;
  if (e.key === 'Enter') { e.preventDefault(); reviewNext(true); }
  else if (e.key === 'ArrowRight') { reviewNext(false); }
  else if (e.key === ' ') { e.preventDefault(); const v = $('rvVideo'); v.paused ? v.play() : v.pause(); }
  else if (/^[1-9]$/.test(e.key)) {
    const qid = r.review.find(id => S.review.picks[id] === undefined) || r.review[r.review.length - 1];
    const q = questionOf(qid); if (!q) return; const n = Number(e.key) - 1;
    const opts = q.type === 'choice' ? q.options.map(o => o.id) : q.type === 'yes_no' ? [true, false] : q.levels.map((_, i) => i + 1);
    if (n < opts.length) { S.review.picks[qid] = opts[n]; renderReview(); }
  }
});

/* ------------------------------------------------ wiring */
$('lang').onclick = () => { lang = lang === 'zh' ? 'en' : 'zh'; localStorage.setItem('sift-lang', lang); translate(); };
document.querySelectorAll('.views button').forEach(b => b.onclick = guard(async () => { setView(b.dataset.view); if (b.dataset.view === 'lib') await loadLibrary(); if (b.dataset.view === 'agents') await loadAgents(); }));
$('openSettings').onclick = () => openSettings();
$('setClose').onclick = () => $('settings').close();
$('testKey').onclick = guard(async () => {
  const box = $('keyResult'); box.hidden = false; box.className = 'set-result'; box.textContent = t('testing'); $('testKey').disabled = true;
  try {
    const r = await api('test_key', { key: $('keyInput').value.trim(), ffmpeg: S.ffmpeg });
    S.health = r.health; renderHealth();
    if (r.ok) { box.textContent = t('keyOk'); $('keyInput').value = ''; setTimeout(() => { if ($('setWhy').hidden === false) $('settings').close(); }, 900); }
    else { box.className = 'set-result bad'; box.textContent = r.reason === 'key_other' ? t('key_other') + (r.detail || '') : t(r.reason); }
  } catch (e) { box.className = 'set-result bad'; box.textContent = e.message; if (e.message === t('no_key')) box.textContent = t('key_empty'); }
  finally { $('testKey').disabled = false; }
});
$('keyInput').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); $('testKey').click(); } });
$('removeKey').onclick = guard(async () => { S.health = await api('remove_key', { ffmpeg: S.ffmpeg }); renderHealth(); toast(t('keyRemoved')); });

/* ------------------------------------------------ agents */
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); }
  catch { const a = el('textarea', {}); a.value = text; document.body.append(a); a.select(); document.execCommand('copy'); a.remove(); }
  toast(t('copiedCfg'));
}
async function loadAgents() { S.agents = (await api('agents', {})).agents; renderAgents(); }
function renderAgents() {
  if (!S.agents) return;
  $('agents').replaceChildren(...S.agents.map(a => {
    const state = a.registered ? ['on', t('connected')] : a.installable && !a.detected ? ['', t('notFound')] : ['', a.installable ? t('notConnected') : t('manual')];
    return el('article', { class: 'agent' },
      el('div', { class: 'agent-top' }, el('h3', { text: a.name }), el('span', { class: 'state ' + state[0], text: state[1] })),
      el('p', { text: tx(a.hint) }),
      a.file ? el('code', { class: 'path', text: a.file }) : null,
      el('pre', { text: a.snippet }),
      el('div', { class: 'actions' },
        a.installable ? el('button', { class: 'btn primary', type: 'button', text: a.registered ? t('reconnect') : t('connect'),
          onclick: guard(async () => { await api('agent_install', { id: a.id }); toast(t('wrote')); await loadAgents(); }) }) : null,
        el('button', { class: 'btn', type: 'button', text: a.installable ? t('copy') : t('copyCmd'), onclick: () => copyText(a.snippet) })));
  }));
  $('agentTry').replaceChildren(...t('agentTry').split('|').map(x => el('li', { text: x })));
}
$('start').onclick = guard(start);
$('trial').onchange = paint;
$('key').oninput = renderHealth;
$('chkKey').onclick = () => openSettings();
$('chkFfmpeg').onclick = () => openSettings();
$('dlgClose').onclick = () => $('dialog').close();
$('gotoLib').onclick = guard(async () => { setMode('find'); setView('lib'); S.filter = 'all'; await loadLibrary(); });
$('gotoReview').onclick = guard(openReview);
$('startReview').onclick = guard(openReview);
$('rvConfirm').onclick = () => reviewNext(true);
$('rvSkip').onclick = () => reviewNext(false);
$('rvExit').onclick = guard(async () => { S.review = null; setView('lib'); S.filter = 'all'; await loadLibrary(); });
$('openSheet').onclick = guard(() => api('open', { output: S.lib.csv }));
for (const [id, format] of [['toResolve', 'resolve'], ['toPremiere', 'premiere']])
  $(id).onclick = guard(async () => { await api('nle', { output: S.lib.csv, format, ids: S.lib.rows.map(x => x.id) }); toast(t('nleDone')); });
let searchTimer; $('query').oninput = () => { if (S.only && !S.ask?.status?.startsWith('run')) { S.only = null; S.onlyLabel = ''; } clearTimeout(searchTimer); searchTimer = setTimeout(guard(async () => { S.query = $('query').value; await loadLibrary(); }), 220); };
function fill(key, vars) { return Object.entries(vars).reduce((s, [k, v]) => s.replace('{' + k + '}', v), t(key)); }
function renderSmartBar() {
  const bar = $('smartBar'), a = S.ask || {};
  $('query').placeholder = t('searchPh'); renderExamples();
  const parts = [];
  if (a.status === 'running') {
    parts.push(el('span', { class: 'grow', text: fill('askRunning', { q: a.question, done: a.done || 0, total: a.total || 0 }) }),
      el('span', { class: 'bar' }, el('i', { style: `width:${a.total ? Math.round(100 * a.done / a.total) : 0}%` })),
      el('button', { class: 'btn ghost', type: 'button', text: t('askStop'), onclick: guard(() => api('ask_stop', {})) }));
  } else if (S.searching) {
    parts.push(el('span', { class: 'grow', text: fill('smartWorking', { q: S.searching }) }));
  } else if (S.only) {
    parts.push(el('span', { class: 'grow', text: S.onlyLabel }),
      el('button', { class: 'btn ghost', type: 'button', text: t('clearSmart'), onclick: guard(async () => { S.only = null; S.onlyLabel = ''; await loadLibrary(); }) }));
  }
  bar.hidden = !parts.length; bar.replaceChildren(...parts);
}
async function runSmart(q) {
  setMode('find');
  if (!S.health.key) { openSettings(t('needKeySearch')); return; }
  q = (q ?? $('query').value).trim(); if (!q || !S.lib) return;
  $('query').value = q; S.searching = q; S.only = null; S.filter = 'all'; renderSmartBar();
  try {
    const res = await api('smart_search', { output: S.lib.csv, query: q, key: $('key').value.trim() });
    S.only = res.matches; S.searchedFor = q; S.onlyLabel = fill('smartFound', { q, n: res.matches.length });
  } finally { S.searching = null; }
  await loadLibrary();
}
$('query').addEventListener('keydown', guard(async e => { if (e.key === 'Enter') { e.preventDefault(); await runSmart(); } }));
$('aiSearch').onclick = guard(() => runSmart());
const EXAMPLES = {
  _: [['有人在笑的镜头', '适合做开头的空镜', '有人说话的近景', '光线很好的户外画面', '有没有拍到车牌'], ['People laughing', 'Establishing shot for an opening', 'Close-up of someone talking', 'Well-lit outdoor shots', 'Is a licence plate visible']],
  privacy: [['拍到了陌生人正脸的', '画面里有手机或电脑屏幕', '能看到门牌或快递单', '拍到小孩的镜头'], ['Strangers’ faces visible', 'Phone or laptop screen in shot', 'House number or parcel label visible', 'Shots with children']],
  'ai-avatar': [['口型对不上的片段', '手部或脸部变形的', '表情自然、可以直接用的', '背景有闪烁或穿帮'], ['Lip sync is off', 'Hands or face look distorted', 'Natural expression, ready to use', 'Flicker or glitches in the background']],
  'ai-video-qa': [['和提示词不符的', '人物或物体变形的', '镜头运动最自然的', '可以直接发布的'], ['Does not match the prompt', 'People or objects warp', 'Smoothest camera movement', 'Ready to publish']],
  interview: [['嘉宾讲到核心观点的段落', '有情绪、有笑声的回答', '适合做开头金句的', '口误或停顿多的'], ['Guest states the key point', 'Emotional answers or laughter', 'A strong opening line', 'Many stumbles or pauses']],
  event: [['全场气氛最热烈的', '舞台上的大合影', '嘉宾致辞', '适合做快剪的人群镜头'], ['Peak crowd energy', 'Group photo on stage', 'Guest speeches', 'Crowd shots for a fast montage']],
  wedding: [['新人对视、牵手的', '亲友流泪或大笑', '交换戒指的特写', '适合做开场的空镜'], ['Couple looking at each other', 'Family crying or laughing', 'Ring exchange close-up', 'Opening establishing shots']],
  product: [['产品特写、细节清楚的', '演示操作步骤的', '有包装开箱的', '背景干净可以做封面的'], ['Clear product close-ups', 'Shows the steps', 'Unboxing', 'Clean background for a cover']],
  vlog: [['旅途风景空镜', '我对着镜头说话的', '吃东西的镜头', '适合做结尾的'], ['Scenery on the road', 'Me talking to camera', 'Eating shots', 'Good for the ending']],
  'talking-head': [['讲得最顺的一条', '有手势和情绪的', '需要重录的', '适合做封面的表情'], ['The smoothest take', 'Gestures and emotion', 'Needs a re-take', 'Good facial expression for a cover']],
  campus: [['校园建筑和标志性地点', '学生上课或讨论', '活动现场人多的', '适合招生宣传的'], ['Campus buildings and landmarks', 'Students in class or discussing', 'Busy event scenes', 'Good for admissions promos']],
};
const HOWTO = [
  [['关键词', '边打字边筛，马上出结果，不花额度。适合找文件名、日期、地点、已有标签。'], ['Keywords', 'Filters as you type, instantly and free. For file names, dates, places and existing tags.'],
    [['厨房', '描述或地点里有这个词'], ['竖屏', '按画幅'], ['2026-10', '按拍摄月份'], ['DJI', '文件名或机位']],
    [['kitchen', 'word in the summary or place'], ['portrait', 'by orientation'], ['2026-10', 'by month'], ['DJI', 'file name or camera']]],
  [['AI 找（按回车）', '用一句话描述你要的画面，AI 根据已有分析结果理解意思来找，几秒出结果，最相关的排前面。'], ['AI search (press Enter)', 'Describe the shot in a sentence; AI reads the existing results for meaning and ranks the best first.'],
    [['适合做片头的空镜', '理解用途'], ['有人在笑、气氛轻松的', '理解情绪'], ['两个人对话的中近景', '理解画面'], ['讲到价格或优惠的片段', '理解说话内容']],
    [['Establishing shot for an intro', 'purpose'], ['People laughing, relaxed mood', 'emotion'], ['Two people talking, medium shot', 'framing'], ['Talks about price or discounts', 'speech']]],
  [['问这些素材', '对当前列表里的素材提一个新问题，Gemini 重新看视频逐条回答。较慢、更耗额度，先筛小范围再问。'], ['Ask these clips', 'Ask a new question about the clips in the list; Gemini watches them again. Slower and uses more quota, so narrow the list first.'],
    [['画面里有没有出现手机屏幕？', '隐私检查'], ['有没有人看镜头？', '找可用镜头'], ['背景里有没有品牌 logo？', '版权检查'], ['是不是在室外拍的？', '补充信息']],
    [['Is a phone screen visible?', 'privacy'], ['Does anyone look at the camera?', 'usable shots'], ['Any brand logo in the background?', 'rights check'], ['Was it shot outdoors?', 'extra info']]],
];
function renderHowto() {
  const zh = lang === 'zh';
  $('howtoGrid').replaceChildren(...HOWTO.map(([z, e, ez, ee], kind) => {
    const [title, desc] = zh ? z : e, items = zh ? ez : ee;
    return el('div', { class: 'howto-card' }, el('h4', { text: title }), el('p', { text: desc }),
      el('ul', {}, items.map(([q, why]) => el('li', {}, el('button', { class: 'try', type: 'button', text: q, onclick: guard(async () => {
        $('query').value = q;
        if (kind === 0) { S.only = null; S.query = q; await loadLibrary(); } else if (kind === 1) await runSmart(q); else $('askShown').focus();
      }) }), el('span', { text: why })))));
  }));
}
function renderExamples() {
  renderHowto();
  const pid = S.lib?.profile?.id, pick = EXAMPLES[pid] || EXAMPLES._, list = pick[lang === 'zh' ? 0 : 1];
  $('examples').replaceChildren(el('span', { text: t('examplesLabel') }), ...list.map(x =>
    el('button', { type: 'button', text: x, title: t('exampleTip'), onclick: guard(() => runSmart(x)) })));
}
$('runPill').onclick = () => setMode('run');
try { $('howto').open = localStorage.getItem('sift.howto') !== 'closed'; } catch { }
$('howto').addEventListener('toggle', () => { try { localStorage.setItem('sift.howto', $('howto').open ? 'open' : 'closed'); } catch { } });
$('backFind').onclick = () => setMode('find');
$('query').addEventListener('focus', () => setMode('find'));
$('askShown').onclick = guard(async () => {
  if (!S.health.key) { openSettings(t('needKeySearch')); return; }
  const ids = S.lib?.rows.map(x => x.id) || []; if (!ids.length) return;
  let question = $('query').value.trim();
  if (!question || (S.only && question === S.searchedFor)) question = (prompt(t('askPrompt'), question) || '').trim();
  if (!question) return;
  if (!confirm(fill('askConfirm', { n: ids.length }))) return;
  S.ask = await api('ask_start', { output: S.lib.csv, ids, question, ffmpeg: S.ffmpeg, key: $('key').value.trim() });
  renderSmartBar(); pollAsk();
});
async function pollAsk() {
  S.ask = await api('ask_status', {}); renderSmartBar();
  if (S.ask.status === 'running') { setTimeout(guard(pollAsk), 1500); return; }
  if (S.ask.status === 'error') { toast(S.ask.error); return; }
  if (S.ask.matches) {
    S.only = S.ask.matches; S.filter = 'all';
    S.onlyLabel = fill('askDone', { q: S.ask.question, n: S.ask.yes }) + (S.ask.errors ? fill('askErrors', { n: S.ask.errors }) : '');
    await loadLibrary();
  }
}
const removeRecords = guard(async ids => {
  if (!ids.length || !confirm(t('removeAsk').replace('{n}', ids.length))) return;
  const res = await api('remove', { output: S.lib.csv, ids });
  if (ids.includes(S.active)) S.active = null;
  toast(`${t('removed')} ${res.removed} ${t('clips')}`); await loadLibrary();
});
$('removeShown').onclick = () => removeRecords(S.lib.rows.map(x => x.id));
$('copyOut').onclick = guard(async () => {
  const { path } = await api('pick', { kind: 'dest' }); if (!path) return;
  const r = await api('copy', { dest: path, ids: S.lib.rows.map(x => x.id) }); toast(`${t('copied')} ${r.copied} ${t('clips')}`);
});
$('exportOut').onclick = guard(async () => {
  const { path } = await api('pick', { kind: 'export' }); if (!path) return;
  const r = await api('export', { output: S.lib.csv, target: path, ids: S.lib.rows.map(x => x.id) }); toast(`${t('exported')} ${r.exported} ${t('clips')}`);
});
document.querySelectorAll('[data-pick]').forEach(b => b.onclick = guard(async () => {
  const kind = b.dataset.pick; const { path } = await api('pick', { kind }); if (!path) return;
  if (kind === 'catalog') { S.output = path; S.filter = 'all'; S.active = null; await loadLibrary(); return; }
  S[kind] = path;
  if (kind === 'ffmpeg') { S.health = await api('health', { ffmpeg: path }); renderHealth(); }
  if (kind === 'input') await suggestCsv(); else renderPaths();
  if (kind === 'output') $('csvHint').textContent = '';
}));

const [profiles, config] = await Promise.all([api('profiles'), api('config')]);
S.profiles = profiles; S.health = await api('health', { ffmpeg: config.ffmpeg_dir });
if (!profiles.find(p => p.id === S.profile)) S.profile = profiles[0]?.id;
S.input = config.input_dir || ''; S.output = config.output_csv || ''; S.ffmpeg = config.ffmpeg_dir || '';
translate();
if (S.input) await suggestCsv();
await poll();
setInterval(poll, 1000);
setView('lib');
if (!S.output) { try { S.output = localStorage.getItem('sift.lastCsv') || ''; } catch { } }
try { if (S.output) { await loadLibrary(); $('query').focus(); } else { renderLibrary(); } }
catch { S.lib = null; renderLibrary(); }
