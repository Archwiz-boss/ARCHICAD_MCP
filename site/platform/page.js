{
  const $ = id => document.getElementById(id);
  // 面積步驟切換
  const tabs = [...document.querySelectorAll('[role=tab]')];
  const pick = t => tabs.forEach(b => {
    const on = b === t;
    b.setAttribute('aria-selected', on); b.tabIndex = on ? 0 : -1;
    $(b.getAttribute('aria-controls')).hidden = !on;
  });
  tabs.forEach((b, i) => {
    b.addEventListener('click', () => pick(b));
    b.addEventListener('keydown', e => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!d) return;
      e.preventDefault();
      const n = tabs[(i + d + tabs.length) % tabs.length];
      pick(n); n.focus();
    });
  });

  // 畫面點擊放大
  const box = document.createElement('dialog');
  box.className = 'zbox'; box.setAttribute('aria-label', '放大預覽');
  box.innerHTML = '<button type="button" class="zclose" aria-label="關閉" title="關閉"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg></button><div class="zpan"><img alt=""></div>';
  document.body.append(box);
  const big = box.querySelector('img'), pan = box.querySelector('.zpan');
  const size = on => box.classList.toggle('full', on);
  const flip = e => {
    const r = big.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    size(!box.classList.contains('full'));
    const n = big.getBoundingClientRect();
    pan.scrollTo(x * n.width - pan.clientWidth / 2, y * n.height - pan.clientHeight / 2);
  };
  document.querySelectorAll('main picture').forEach(p => {
    const img = p.querySelector('img'), b = document.createElement('button');
    b.type = 'button'; b.className = 'zoom'; b.setAttribute('aria-label', '放大預覽：' + img.alt);
    p.replaceWith(b); b.append(p);
    b.addEventListener('click', () => {
      big.src = img.getAttribute('src'); big.alt = img.alt;
      big.width = img.getAttribute('width'); big.height = img.getAttribute('height');
      box.classList.toggle('tall', +img.getAttribute('height') > +img.getAttribute('width'));
      box.setAttribute('aria-label', '放大預覽：' + img.alt); box.style.setProperty('--ar', img.getAttribute('width') / img.getAttribute('height'));
      size(false); box.showModal(); document.documentElement.style.overflow = 'hidden'; pan.scrollTo(0, 0);
    });
  });
  big.addEventListener('click', flip);
  box.querySelector('.zclose').addEventListener('click', () => box.close());
  let down = null;
  box.addEventListener('pointerdown', e => { down = e.target; });
  box.addEventListener('click', e => { if (e.target === box && down === box) box.close(); });
  box.addEventListener('close', () => { document.documentElement.style.overflow = ''; });

  // 能力對照：y 有、h 部分、x 沒有
  $('mx').innerHTML = [['查詢與檢核模型', 'y', 'y'], ['不規則區域自動拆算式', 'x', 'y'], ['分類小計與圖面連動', 'x', 'y'], ['容積與陽台檢討算式', 'x', 'h'], ['逐室採光通風', 'h', 'h'], ['結構圖與模型比對', 'x', 'h'], ['情境圖標註、收藏與放回圖紙', 'x', 'h'], ['Archicad 內的面板與 AI 對話', 'x', 'y'], ['內建圖庫物件', 'x', 'h'], ['出圖前圖冊檢查', 'h', 'y'], ['建照電子申請書', 'x', 'h'], ['Archicad 25–29 與 macOS', 'h', 'x']]
    .map(r => `<tr><td>${r[0]}</td>${r.slice(1).map(v => `<td><i class="m ${v}" role="img" aria-label="${{ y: '有', h: '部分或待驗證', x: '沒有' }[v]}"></i></td>`).join('')}</tr>`).join('');
}
