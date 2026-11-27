async function 刷新报告() {
  const rows = await 租约台.getJSON('/api/互证');
  const tb = document.getElementById('报告表');
  tb.innerHTML = '';
  for (const r of rows) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(r.报告号) + '</td>' +
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.时刻)) + '</td>' +
      '<td>' + 租约台.安全文本(r.结论) + '</td>' +
      '<td>' + (r.是否对齐 ? '对齐' : '有差异') + '</td>' +
      '<td>' + 租约台.安全文本(r.差异摘要) + '</td>';
    tb.appendChild(tr);
  }
}

async function 刷新留痕() {
  const rows = await 租约台.getJSON('/api/留痕');
  const tb = document.getElementById('留痕表');
  tb.innerHTML = '';
  for (const r of rows.slice(0, 30)) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.时刻)) + '</td>' +
      '<td>' + 租约台.安全文本(r.操作) + '</td>' +
      '<td>' + 租约台.安全文本(r.租约号) + '</td>' +
      '<td>' + 租约台.安全文本(r.详情) + '</td>';
    tb.appendChild(tr);
  }
}

async function 刷新规认() {
  const v = await 租约台.getJSON('/api/规版本');
  document.getElementById('现行规').textContent =
    '现行规 v' + v.版本号 + ' · 认规指纹 ' + v.指纹 + ' · 续约窗 ' + v.续约窗秒数 + ' 秒' +
    (v.规一致 ? '' : ' · 规约与指纹不一致');
  const 册 = await 租约台.getJSON('/api/切流册');
  const tb = document.getElementById('切流表');
  tb.innerHTML = '';
  for (const r of 册.slice(0, 20)) {
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>' + 租约台.安全文本(租约台.格式化时刻(r.时刻)) + '</td>' +
      '<td>' + 租约台.安全文本('v' + r.旧版本 + ' ' + r.旧指纹) + '</td>' +
      '<td>' + 租约台.安全文本('v' + r.新版本 + ' ' + r.新指纹) + '</td>' +
      '<td>' + 租约台.安全文本(r.变更键) + '</td>';
    tb.appendChild(tr);
  }
}

function 填规认明细(rep) {
  const box = document.getElementById('规认明细');
  box.textContent =
    '现行规 v' + rep.现行规版本 + ' 指纹 ' + rep.现行规指纹 +
    ' · 续约窗 ' + rep.现行续约窗秒数 + ' 秒\n' +
    '合法续约: ' + ((rep.合法续约 || []).join(', ') || '无') + '\n' +
    '旧规影子: ' + ((rep.旧规影子 || []).join(', ') || '无') +
    ' · 影子数 ' + rep.旧规影子数 + '\n' +
    '未知规口径: ' + ((rep.未知规口径 || []).join(', ') || '无') +
    ' · 未知规数 ' + rep.未知规数;
}

document.getElementById('跑互证').onclick = async () => {
  const rep = await 租约台.postJSON('/api/互证/跑', {});
  document.getElementById('互证详情').textContent = JSON.stringify(rep, null, 2);
  填规认明细(rep);
  await 刷新报告();
  await 刷新留痕();
};

刷新规认();
刷新报告();
刷新留痕();
