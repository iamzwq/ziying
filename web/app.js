const $ = id => document.getElementById(id);
const paths = {
  studio:'M3 6h18v15H3zM3 11h18M4 6l4 5m3-5 4 5m3-5 3 4M10 14l4 2-4 2z',
  library:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  gear:'M10 2h4l.7 3 2 .9 2.8-1 2 3.5-2.1 2.1v3l2.1 2.1-2 3.5-2.8-1-2 .9-.7 3h-4l-.7-3-2-.9-2.8 1-2-3.5 2.1-2.1v-3L2.5 8.4l2-3.5 2.8 1 2-.9z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
  edit:'M12 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-7M9 15l1-4L19 2l3 3-9 9zM17 4l3 3',
  file:'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h4',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
  trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7',
  mic:'M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 10v1a7 7 0 1 0 14 0v-1M12 18v4M9 22h6',
  wave:'M2 10v4m4-8v12m4-16v20m4-15v10m4-12v14m4-10v6',
  down:'M5 9l7 7 7-7',
  volume:'M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8m3-11q6 7 0 14',
  mute:'M3 9h4l5-5v16l-5-5H3zM16 9l6 6m0-6-6 6',
  palette:'M13 2C6 2 2 7 2 12s4 10 10 10c4 0-1-5 4-5 8 0 8-15-3-15ZM7 12h.5M10 7h.5M15 7h.5M18 12h.5',
  film:'M2 5h20v14H2zM6 5v14M18 5v14M2 10h4M2 14h4M18 10h4M18 14h4M10 10l4 2-4 2z',
  phone:'M6 2h12v20H6zM11 19h2',
  check:'M4 12l5 5L20 6',
  magic:'M10 3Q9 12 2 13q7 1 8 9 1-8 9-9-8-1-9-10ZM19 2v6m-3-3h6M19 17v5m-2.5-2.5h5',
  play:'M6 3l14 9-14 9z',
  pause:'M6 4h3v16H6zM15 4h3v16h-3z',
  full:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  back:'M20 12H4l7-7M4 12l7 7',
  folder:'M2 5h8l2 3h10v12H2zM2 10h20',
  download:'M12 3v12l6-6m-6 6L6 9M3 15v6h18v-6'
};
function icon(name) {
  return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
}
document.querySelectorAll('[data-icon]').forEach(i => i.outerHTML = icon(i.dataset.icon));
document.querySelector(`[data-route="${location.pathname}"]`).classList.add('active');
let timer;
function notify(message) {
  $('toast').textContent = message;
  $('toast').hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => $('toast').hidden = true, 4500);
}
async function api(path, data) {
  const options = data ? {
    method:'POST', headers:{'Content-Type':'application/json','X-Ziying':'studio'}, body:JSON.stringify(data)
  } : {};
  const res = await fetch('/api/' + path, options);
  if (!res.headers.get('content-type')?.includes('application/json')) throw Error('服务异常，请检查本机服务。');
  const result = await res.json();
  if (!res.ok) throw Error(result.error);
  return result;
}
function time(seconds) {
  const pad = n => String(n).padStart(2, '0');
  return `${pad(Math.floor(seconds/60))}:${pad(Math.floor(seconds%60))}`;
}
function fill(input) {
  input.style.setProperty('--fill', (input.value-input.min)/(input.max-input.min)*100+'%');
}
async function settings() {
  $('settings').hidden = false;
  const form = $('settingsForm');
  function mark(id, configured) {
    $(id).textContent = configured ? '已配置' : '未配置';
    $(id).classList.toggle('on', configured);
  }
  function populate(config) {
    mark('aiState', config.configured);
    if (!config.configured) return;
    $('base').value = config.base;
    $('model').value = config.model;
    $('key').value = '';
    $('key').placeholder = '已加密保存，留空沿用原密钥';
  }
  populate(await api('settings'));
  async function submit(test) {
    if (!form.reportValidity()) return;
    const out = $('feedback');
    const data = {base:$('base').value.trim(), model:$('model').value.trim(), key:$('key').value.trim()};
    out.className = '';
    out.textContent = test ? '正在连接模型…' : '正在保存…';
    for (const el of form.elements) el.disabled = true;
    try {
      const res = await api(test ? 'settings/test' : 'settings', data);
      if (!test) populate(res);
      out.textContent = test ? '连接成功，模型已响应。' : '设置已保存，返回创作台即可使用 AI 导演。';
    } catch (err) {
      out.className = 'error';
      out.textContent = err.message;
    } finally {
      for (const el of form.elements) el.disabled = false;
    }
  }
  $('test').onclick = () => submit(true);
  form.onsubmit = e => { e.preventDefault(); submit(false); };

  const qwen = $('qwenForm');
  function saved(config) {
    mark('qwenState', config.configured);
    if (!config.configured) return;
    $('qwenKey').value = '';
    $('qwenKey').placeholder = '已加密保存，输入新密钥可替换';
  }
  saved(await api('settings/qwen'));
  qwen.onsubmit = async e => {
    e.preventDefault();
    const out = $('qwenFeedback'), data = {key:$('qwenKey').value.trim()};
    out.className = '';
    out.textContent = '正在验证…';
    for (const el of qwen.elements) el.disabled = true;
    try {
      saved(await api('settings/qwen', data));
      out.textContent = '已保存，返回创作台即可选择千问音色。';
    } catch (err) {
      out.className = 'error';
      out.textContent = err.message;
    } finally {
      for (const el of qwen.elements) el.disabled = false;
    }
  };
}
async function library() {
  $('library').hidden = false;
  const works = await api('works');
  const showEmpty = () => {
    if (!$('works').children.length) $('works').textContent = '还没有作品，生成的视频会自动保存在这里。';
  };
  for (const work of works) {
    const item = document.createElement('div');
    item.className = 'card work';
    item.innerHTML = '<a><video muted preload="metadata"></video><div><strong></strong><small></small><small></small></div></a>'
      + `<div class="tools"><button type="button" class="outline open">${icon('folder')}打开文件夹</button>`
      + `<button type="button" class="outline remove">${icon('trash')}删除</button></div>`;
    item.querySelector('a').href = '/?work=' + work.id;
    const video = item.querySelector('video'), source = `/api/works/${work.id}/video#t=0.8`;
    video.src = source;
    if (work.title) video.poster = `/api/works/${work.id}/cover`;
    item.querySelector('.open').onclick = () => api(`works/${work.id}/reveal`, {}).catch(err => notify(err.message));
    const remove = item.querySelector('.remove');
    remove.onclick = async () => {
      if (!confirm('确定删除这个作品吗？\n视频、封面、配音和原稿会从磁盘永久删除，无法恢复。')) return;
      remove.disabled = true;
      // Stop loading the video so the server releases the file.
      video.removeAttribute('src');
      video.load();
      try {
        await api(`works/${work.id}/delete`, {});
        item.remove();
        showEmpty();
      } catch (err) {
        video.src = source;
        remove.disabled = false;
        notify(err.message);
      }
    };
    item.querySelector('strong').textContent = work.title ? `${work.title}｜${work.script.text}` : work.script.text;
    item.querySelector('small').textContent = `${time(Math.round(work.duration))} · ${work.count} 个镜头 · ${work.script.ai ? 'AI 导演' : '规则体验'}`;
    item.querySelector('small:last-child').textContent = work.created.replace('T',' ');
    $('works').append(item);
  }
  showEmpty();
}

const sample = '圆明园还在的时候，普通人连进去看一眼，都可能被脊杖、流放。那时候，园子是皇家的，风景是皇家的，连欣赏风景的资格，都不是普通人的。\n\n可等到英法联军一把火烧掉圆明园，口号变了。\n\n从前是闲人免进，如今是国耻，匹夫有责。\n\n守着的时候，百姓没有份；丢掉的时候，百姓有责任。享受荣华富贵的是少数人，承担失去之痛的却是所有人。\n\n平时把百姓挡在门外，出事了却把百姓推到责任面前。园子完好无损的时候，普通人不配靠近；园子化为灰烬的时候，普通人却必须为它感到耻辱。\n\n权利不属于百姓，责任却要百姓一起扛。';
const movie = $('movie'), seek = $('seek'), audio = new Audio();
const script = $('script'), rate = $('rate'), voice = $('voice'), title = $('title');
const style = () => $('editor').elements.style.value;
const isQwen = () => voice.value.endsWith('_v3.1');
let ai = false;
function draft() {
  return {text:script.value, voice:voice.value, rate:Number(rate.value), style:style(), ai, title:title.value.trim()};
}
// Qwen bills ¥1.4 per 10,000 characters and counts each Chinese character twice.
function price(text) {
  const yuan = ([...text].length + (text.match(/\p{Script=Han}/gu)?.length || 0)) * 1.4 / 10000;
  return yuan < .01 ? '不足 ¥0.01' : `约 ¥${yuan.toFixed(2)}`;
}
function refresh() {
  const speed = 1+rate.value/100;
  $('speed').textContent = `${speed.toFixed(rate.value%10 ? 2 : 1)}x`;
  $('chars').textContent = script.value.length;
  $('estimate').textContent = `预计 ${Math.ceil(script.value.trim().length/(4.6*speed))} 秒`
    + (isQwen() && script.value.trim() ? ` · 配音${price(script.value.trim())}` : '');
  audio.playbackRate = speed;
  fill(rate);
  try {
    sessionStorage.setItem('draft', JSON.stringify(draft()));
  } catch (err) {
    if (err.name !== 'QuotaExceededError') throw err;
    notify('浏览器空间不足，草稿未保存。仍可生成视频，请先备份文案。');
  }
}
function loadDraft(s) {
  script.value = s.text;
  title.value = s.title || '';
  voice.value = s.voice;
  rate.value = s.rate;
  $('editor').elements.style.value = s.style;
  refresh();
}
function preview(work) {
  movie.pause();
  movie.poster = work ? (work.title ? `/api/works/${work.id}/cover` : '') : `/static/${style()}.png`;
  movie.src = work ? `/api/works/${work.id}/video` : `/static/${style()}.mp4`;
  $('badge').hidden = Boolean(work);
  $('actions').hidden = !work;
  $('make').querySelector('span').textContent = '生成视频';
  if (work) {
    $('download').href = movie.src;
    $('download').download = `字映-${work.id.slice(0,8)}.mp4`;
    $('reveal').onclick = () => api(`works/${work.id}/reveal`, {}).catch(err => notify(err.message));
  }
}
function player() {
  const toggle = () => {
    if (movie.paused) {
      audio.pause();
      movie.play().catch(err => notify(err.message));
    } else movie.pause();
  };
  $('listen').onclick = () => {
    if (!audio.paused) return audio.pause();
    movie.pause();
    const qwen = isQwen();
    audio.src = qwen ? `/api/voices/${voice.value}/sample` : `/static/${voice.value}.mp3`;
    audio.playbackRate = 1+rate.value/100;
    audio.play().catch(err => notify(qwen ? '试听失败，请检查设置中的千问 API Key。' : err.message));
  };
  audio.onplay = () => $('listen').innerHTML = icon('pause');
  audio.onpause = () => $('listen').innerHTML = icon('volume');
  voice.onchange = () => audio.pause();
  movie.onclick = $('play').onclick = toggle;
  movie.onplay = () => {
    $('badge').hidden = true;
    $('play').innerHTML = icon('pause');
  };
  movie.onpause = () => $('play').innerHTML = icon('play');
  movie.onerror = () => notify('视频加载失败，请检查文件和浏览器的 H.264 支持。');
  movie.ontimeupdate = movie.onloadedmetadata = () => {
    const duration = movie.duration || 0;
    seek.value = duration ? 1000*movie.currentTime/duration : 0;
    fill(seek);
    $('elapsed').textContent = time(movie.currentTime);
    $('duration').textContent = time(Math.round(duration));
  };
  seek.oninput = () => {
    if (movie.duration) movie.currentTime = movie.duration * seek.value/1000;
    fill(seek);
  };
  $('mute').onclick = () => {
    movie.muted = !movie.muted;
    $('mute').innerHTML = icon(movie.muted ? 'mute' : 'volume');
  };
  $('full').onclick = () => {
    movie.controls = true;
    movie.requestFullscreen().catch(err => {movie.controls = false; notify(err.message);});
  };
  document.onfullscreenchange = () => {movie.controls = !!document.fullscreenElement;};
}

async function watch(job) {
  $('inputs').disabled = $('make').disabled = true;
  $('failure').hidden = $('player').hidden = $('actions').hidden = true;
  $('progress').hidden = false;
  $('make').querySelector('span').textContent = '正在生成…';
  audio.pause();
  movie.pause();
  if (innerWidth <= 900) $('progress').scrollIntoView({behavior:'smooth',block:'center'});
  try {
    while (job.status === 'running') {
      $('step').textContent = job.stage;
      $('progress').querySelector('progress').value = job.progress;
      $('percent').textContent = job.progress + '%';
      await new Promise(resolve => setTimeout(resolve, 650));
      const next = await api('jobs/current');
      if (next?.id !== job.id) throw Error('任务状态已变更，请到作品库查看成片。');
      job = next;
    }
    if (job.status !== 'done') throw Error(job.stage);
    preview(job.result);
    history.replaceState(null,'','/?work='+job.id);
    notify(`生成完成 · ${job.result.count} 个镜头`);
  } catch (err) {
    $('failure').hidden = false;
    $('failure').textContent = err.message;
    $('make').querySelector('span').textContent = '重新生成';
    $('actions').hidden = !movie.src.includes('/api/works/');
  } finally {
    $('inputs').disabled = $('make').disabled = $('player').hidden = false;
    $('progress').hidden = true;
  }
}

async function studio() {
  $('studio').hidden = false;
  const [config, job] = await Promise.all([api('settings'), api('jobs/current')]);
  ai = config.configured;
  $('mode').innerHTML = icon('magic') + (ai ? 'AI 导演已启用' : '规则体验 · 配置 AI 导演 →');
  const uid = new URLSearchParams(location.search).get('work');
  const work = uid && (await api('works')).find(w => w.id === uid);
  const running = job?.status === 'running';
  const initial = { ...draft(), text:sample };
  loadDraft(work?.script || (running ? job.script : JSON.parse(sessionStorage.getItem('draft'))) || initial);
  player();
  preview(work);
  $('editor').oninput = e => {
    refresh();
    if (e.target.name === 'style') preview(null);
  };
  $('example').onclick = () => {script.value = sample; refresh();};
  $('clear').onclick = () => {script.value = ''; script.focus(); refresh();};
  $('make').disabled = false;
  $('editor').onsubmit = async e => {
    e.preventDefault();
    $('make').disabled = true;
    try {
      await watch(await api('jobs', draft()));
    } catch (err) {
      $('make').disabled = false;
      notify(err.message);
    }
  };
  if (running && !work) await watch(job);
}
const init = {'/':studio, '/settings':settings, '/library':library};
init[location.pathname]().catch(err => notify(err.message));
