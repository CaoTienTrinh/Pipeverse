export interface Account {
  id: string;
  name: string;
  username: string;
  role: "ADMIN" | "USER";
  active: boolean;
  change: boolean;
  email: string;
  created: string;
  last: string;
  by: string;
  credentialRevision?: string;
  passwordHash?: string;
  password?: string;
}
export const accounts = (() => {
  const storageKey = "vasha-demo-accounts-v1";
  const sessionKey = "vasha-demo-account-id";
  const sessionRevision = "vasha-account-session-revision";
  const initialAdmin: Account = {
    id: "u1",
    name: "Quản trị viên VASHA",
    username: "admin",
    passwordHash:
      "70a2dd7f4d5d46cb33c82b1ced52d4a804d280276419eb302fc24f3ad4469af7",
    email: "",
    role: "ADMIN",
    active: true,
    change: true,
    created: "Khởi tạo",
    last: "Chưa đăng nhập",
    by: "Khởi tạo",
  };

  function list(): Account[] {
    const stored = localStorage.getItem(storageKey);
    const saved: Account[] = stored ? JSON.parse(stored) : [];
    const admin = saved.find((account) => account.id === initialAdmin.id);
    return [
      admin?.username === initialAdmin.username
        ? { ...initialAdmin, ...admin }
        : { ...initialAdmin },
      ...saved.filter(
        (account) =>
          account.id !== initialAdmin.id &&
          account.role === "USER" &&
          account.username.toLowerCase() !== initialAdmin.username,
      ),
    ];
  }

  return {
    list,
    async matches(user: Account, password: string) {
      return user.passwordHash
        ? user.passwordHash === (await this.hashPassword(password))
        : user.password === password;
    },
    async updatePassword(user: Account, password: string, change: boolean) {
      user.passwordHash = await this.hashPassword(password);
      delete user.password;
      user.change = change;
      user.credentialRevision = crypto.randomUUID();
    },
    async hashPassword(password: string) {
      const digest = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(password),
      );
      return Array.from(new Uint8Array(digest), (value) =>
        value.toString(16).padStart(2, "0"),
      ).join("");
    },
    save(accounts: Account[]) {
      localStorage.setItem(storageKey, JSON.stringify(accounts));
    },
    current() {
      const id = sessionStorage.getItem(sessionKey);
      const revision = sessionStorage.getItem(sessionRevision) ?? "";
      return list().find(
        (account) =>
          account.active &&
          account.id === id &&
          (account.credentialRevision ?? "") === revision,
      );
    },
    signIn(account: Account) {
      sessionStorage.setItem(sessionKey, account.id);
      sessionStorage.setItem(sessionRevision, account.credentialRevision ?? "");
    },
    signOut() {
      sessionStorage.removeItem(sessionKey);
      sessionStorage.removeItem(sessionRevision);
    },
  };
})();

Object.assign(globalThis, { VashaAccounts: accounts });
