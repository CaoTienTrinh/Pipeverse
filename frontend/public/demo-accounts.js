globalThis.VashaAccounts = (() => {
  const storageKey = 'vasha-demo-accounts-v1';
  const sessionKey = 'vasha-demo-account-id';
  const sessionRevision = 'vasha-account-session-revision';
  const initialAdmin = {
    id: 'u1', name: 'Quản trị viên VASHA', username: 'admin', passwordHash: '70a2dd7f4d5d46cb33c82b1ced52d4a804d280276419eb302fc24f3ad4469af7',
    email: '', role: 'ADMIN', active: true, change: true, created: 'Khởi tạo', last: 'Chưa đăng nhập',
    by: 'Khởi tạo',
  };

  function list() {
    const stored = localStorage.getItem(storageKey);
    const saved = stored ? JSON.parse(stored) : [];
    const admin = saved.find(account => account.id === initialAdmin.id);
    return [
      admin?.username === initialAdmin.username
        ? { ...initialAdmin, ...admin } : { ...initialAdmin },
      ...saved.filter(account => account.id !== initialAdmin.id && account.role === 'USER'
        && account.username.toLowerCase() !== initialAdmin.username),
    ];
  }

  return {
    list,
    async hashPassword(password) {
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(password));
      return Array.from(new Uint8Array(digest), value => value.toString(16).padStart(2, '0')).join('');
    },
    save(accounts) { localStorage.setItem(storageKey, JSON.stringify(accounts)); },
    current() {
      const id = sessionStorage.getItem(sessionKey);
      const revision = sessionStorage.getItem(sessionRevision) ?? '';
      return list().find(account => account.active && account.id === id && (account.credentialRevision ?? '') === revision);
    },
    signIn(account) {
      sessionStorage.setItem(sessionKey, account.id);
      sessionStorage.setItem(sessionRevision, account.credentialRevision ?? '');
    },
    signOut() {
      sessionStorage.removeItem(sessionKey);
      sessionStorage.removeItem(sessionRevision);
    },
  };
})();
