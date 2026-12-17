"use strict";
const form = document.getElementById('settings');
const fields = document.getElementById('fields');
const statusEl = document.getElementById('status');
const picker = document.getElementById('avatar-picker');
const previewBox = document.getElementById('avatar-preview');
const previewName = document.getElementById('preview-name');
const previewAccount = document.getElementById('preview-account');

const TONES = {
  violet: { bg: '#f0ecfc', fg: '#55418e', border: '#dcd2f8' },
  sky: { bg: '#eaf4fe', fg: '#2c5678', border: '#c7e0f7' },
  mint: { bg: '#eef9f2', fg: '#245c43', border: '#bfe3cc' },
  amber: { bg: '#fef7df', fg: '#755618', border: '#ebd99e' },
  rose: { bg: '#fdf1f6', fg: '#7a3656', border: '#f3cde0' },
  ink: { bg: '#ecebf1', fg: '#25262d', border: '#d6d4e0' },
};
const PRESETS = [
  'tone:violet', 'tone:sky', 'tone:mint', 'tone:amber', 'tone:rose', 'tone:ink',
  'emoji:🦉', 'emoji:🦊', 'emoji:🔭', 'emoji:🧪', 'emoji:📚', 'emoji:🌱',
];
const ROLES = { student: '学生', teacher: '教师', administrator: '管理员' };

let selectedAvatar = 'tone:violet';
let currentUser = null;

function showStatus(message, state = '') {
  statusEl.textContent = message;
  if (state) statusEl.dataset.state = state;
  else delete statusEl.dataset.state;
}

function avatarAppearance(avatar, name) {
  const initial = (String(name || '').trim()[0] || '研').toUpperCase();
  if (avatar && avatar.startsWith('emoji:')) {
    return { text: avatar.slice(6), ...TONES.violet };
  }
  const key = avatar && avatar.startsWith('tone:') ? avatar.slice(5) : 'violet';
  return { text: initial, ...(TONES[key] || TONES.violet) };
}

function renderPreview() {
  const name = form.elements.name.value.trim() || currentUser?.name || '';
  const style = avatarAppearance(selectedAvatar, name);
  previewBox.textContent = style.text;
  previewBox.style.background = style.bg;
  previewBox.style.color = style.fg;
  previewBox.style.borderColor = style.border;
  previewName.textContent = name || '未命名';
  if (currentUser) {
    previewAccount.textContent = `${currentUser.username} · ${ROLES[currentUser.role] || currentUser.role}`;
  }
}

function renderPicker() {
  const name = form.elements.name.value.trim() || currentUser?.name || '';
  picker.innerHTML = '';
  PRESETS.forEach(preset => {
    const style = avatarAppearance(preset, name);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'avatar-option' + (selectedAvatar === preset ? ' selected' : '');
    btn.setAttribute('role', 'radio');
    btn.setAttribute('aria-checked', String(selectedAvatar === preset));
    btn.style.background = style.bg;
    btn.style.color = style.fg;
    btn.textContent = style.text;
    btn.addEventListener('click', () => {
      selectedAvatar = preset;
      renderPicker();
      renderPreview();
    });
    picker.appendChild(btn);
  });
}

async function api(path, body) {
  const response = await fetch('/api/' + path, {
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw Error(result.error || '请求失败');
  return result;
}

form.elements.name.addEventListener('input', () => {
  renderPreview();
  renderPicker();
});

api('me').then(res => {
  if (!res.user) {
    showStatus('请先登录后再修改个人设置。', 'error');
    return;
  }
  currentUser = res.user;
  document.getElementById("codex-settings").hidden = currentUser.role !== "student";
  form.elements.name.value = res.user.name || '';
  selectedAvatar = res.user.avatar || 'tone:violet';
  fields.disabled = false;
  renderPreview();
  renderPicker();
  showStatus('');
}).catch(err => {
  showStatus(err.message, 'error');
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const name = form.elements.name.value.trim();
  if (!name) {
    showStatus('请输入显示名称。', 'error');
    return;
  }
  fields.disabled = true;
  showStatus('正在保存…');
  try {
    const res = await api('profile', { name, avatar: selectedAvatar });
    currentUser = res.user;
    renderPreview();
    renderPicker();
    showStatus('个人设置已保存。', 'success');
  } catch (err) {
    showStatus(err.message, 'error');
  } finally {
    fields.disabled = false;
  }
});
