export const $ = (id) => document.getElementById(id);
export const escapeHTML = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const formatMinutes = (n) => n == null ? '未填写' : `${Number(n.toFixed(4))} 分钟`;
const params = new URLSearchParams(location.search);
if (params.has('key')) {
  localStorage.setItem('sop-access', params.get('key'));
  history.replaceState(null, '', location.pathname);
}
export function toast(message) {
  $('toast').textContent = message; $('toast').hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { $('toast').hidden = true; }, 4500);
}
export async function api(url, options = {}) {
  const headers = {'X-Access-Key': localStorage.getItem('sop-access') || '', ...options.headers};
  const admin = sessionStorage.getItem('sop-admin');
  if (admin) headers.Authorization = `Bearer ${admin}`;
  if (options.body && typeof options.body !== 'string') {
    options.body = JSON.stringify(options.body); headers['Content-Type'] = 'application/json';
  }
  let response;
  try { response = await fetch(url, {...options, headers}); }
  catch { throw new Error('网络连接中断，请检查网络后重试。'); }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error(data.error || '请求失败，请重试'); error.status = response.status; throw error;
  }
  return response.headers.get('Content-Type').includes('text/csv') ? response.blob() : response.json();
}
export async function accessGate(ready) {
  $('access-form').addEventListener('submit', async (event) => {
    event.preventDefault(); let value = $('access-code').value.trim();
    try { value = new URL(value).searchParams.get('key') || value; } catch {}
    localStorage.setItem('sop-access', value); await start();
  });
  async function start() {
    try { await api('/api/stats'); $('access-gate').hidden = true; await ready(); }
    catch (error) { $('access-gate').hidden = false; toast(error.message); }
  }
  if (localStorage.getItem('sop-access')) await start();
  else $('access-gate').hidden = false;
}
