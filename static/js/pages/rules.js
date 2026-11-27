let 规缓存 = {};
let 版本缓存 = null;

async function 加载规() {
  规缓存 = await 租约台.getJSON('/api/租账规');
  版本缓存 = await 租约台.getJSON('/api/规版本');
  const box = document.getElementById('规表单');
  box.innerHTML = '<h2>当前规约</h2>';
  const 头 = document.createElement('p');
  头.className = '说明';
  头.id = '规版本行';
  头.textContent =
    '现行规 v' + 版本缓存.版本号 + ' · 认规指纹 ' + 版本缓存.指纹 +
    ' · 续约窗 ' + 版本缓存.续约窗秒数 + ' 秒' +
    (版本缓存.规一致 ? '' : ' · 规约与认规指纹不一致，请重存');
  box.appendChild(头);
  for (const [k, v] of Object.entries(规缓存)) {
    const wrap = document.createElement('div');
    wrap.className = '表单行';
    const 标 = k === '续约窗秒数' ? k + '（秒）' : k;
    wrap.innerHTML =
      '<div class="项"><label>' + 租约台.安全文本(标) + '</label>' +
      '<input data-key="' + 租约台.安全文本(k) + '" value="' + 租约台.安全文本(v) + '"/></div>';
    box.appendChild(wrap);
  }
}

document.getElementById('保存规').onclick = async () => {
  const msg = document.getElementById('规消息');
  const body = {};
  document.querySelectorAll('#规表单 input[data-key]').forEach((inp) => {
    body[inp.dataset.key] = inp.value;
  });
  try {
    await 租约台.postJSON('/api/租账规', body);
    await 加载规();
    msg.textContent = '已保存 · 现行规 v' + 版本缓存.版本号 + ' 指纹 ' + 版本缓存.指纹 +
      ' · 续约窗 ' + 版本缓存.续约窗秒数 + ' 秒';
  } catch (e) {
    msg.textContent = e.message;
  }
};

加载规();
