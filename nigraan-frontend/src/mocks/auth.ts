import type { LoginRequest, LoginResponse, User } from "../types";

/**
 * Mock auth provider used at the 30% milestone before the FastAPI M01
 * backend is wired up. Replace with real /auth/* calls post-30%.
 *
 * Demo accounts (any of these emails + password "demo"):
 *   - operator@nigraan.local         → OPERATOR
 *   - command@nigraan.local          → SECURITY_COMMAND
 *   - guard@nigraan.local            → FIELD_GUARD
 *   - admin@nigraan.local            → ADMIN
 *   - manager@nigraan.local          → SOCIETY_MANAGER
 */

const ACCOUNTS: Record<string, User> = {
  "operator@nigraan.local": {
    user_id: "usr_op_001",
    email: "operator@nigraan.local",
    role: "OPERATOR",
    full_name: "Asma Khan",
    badge: "NGR-1042",
    language: "EN",
    is_active: true,
  },
  "command@nigraan.local": {
    user_id: "usr_cmd_001",
    email: "command@nigraan.local",
    role: "SECURITY_COMMAND",
    full_name: "Tariq Mahmood",
    badge: "NGR-2007",
    language: "EN",
    is_active: true,
  },
  "guard@nigraan.local": {
    user_id: "usr_grd_001",
    email: "guard@nigraan.local",
    role: "FIELD_GUARD",
    full_name: "Bilal Ahmed",
    badge: "NGR-3514",
    // Urdu by default — guards are the cohort least comfortable in English,
    // so the RTL path stays exercised in dev instead of rotting.
    language: "UR",
    is_active: true,
  },
  "admin@nigraan.local": {
    user_id: "usr_adm_001",
    email: "admin@nigraan.local",
    role: "ADMIN",
    full_name: "Sana Iqbal",
    badge: "NGR-9001",
    language: "EN",
    is_active: true,
  },
  "manager@nigraan.local": {
    user_id: "usr_mgr_001",
    email: "manager@nigraan.local",
    role: "SOCIETY_MANAGER",
    full_name: "Imran Yousaf",
    badge: "NGR-5500",
    language: "EN",
    is_active: true,
  },
};

const PASSWORD = "demo";
const STORAGE_KEY = "nigraan.auth";

type Result<T> = { ok: true; data: T } | { ok: false; error: { message: string } };

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

export const mockAuth = {
  async login(req: LoginRequest): Promise<Result<LoginResponse>> {
    await delay(280);
    const user = ACCOUNTS[req.email.toLowerCase()];
    if (!user || req.password !== PASSWORD) {
      return { ok: false, error: { message: "Invalid credentials" } };
    }
    return {
      ok: true,
      data: {
        access_token: `mock.${user.user_id}.${Date.now()}`,
        refresh_token: `mock-refresh.${user.user_id}.${Date.now()}`,
        user: { ...user, last_login: new Date().toISOString() },
      },
    };
  },

  async me(): Promise<Result<User>> {
    await delay(80);
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return { ok: false, error: { message: "Not authenticated" } };
      const session = JSON.parse(raw);
      if (!session.user) return { ok: false, error: { message: "Not authenticated" } };
      return { ok: true, data: session.user as User };
    } catch {
      return { ok: false, error: { message: "Not authenticated" } };
    }
  },
};
