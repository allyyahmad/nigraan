import { baseApi } from "@/store/baseApi";
import type {
  AIConfig,
  AIConfigUpdate,
  Account,
  AccountCreate,
  AccountCreated,
  AccountUpdate,
  AuditPage,
  BackupStatus,
  EmailSetup,
  EmailTestResult,
  Health,
  InvitationSent,
} from "@/types";

/** The audit log's filters (FR-M13-06); empty ones are left out. */
export interface AuditFilter {
  since?: string;
  until?: string;
  action?: string;
  actor?: string;
  limit?: number;
  offset?: number;
}

/**
 * The administrator's accounts (B2, FR-M13-02). Every change answers with the
 * account as it now is, and refreshes the list.
 */

export type AccountAction = "lock" | "unlock" | "deactivate" | "reactivate" | "totp/reset";

const LIST = [{ type: "Account" as const, id: "LIST" }];

export const adminApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    accounts: builder.query<Account[], void>({
      query: () => "/admin/users",
      providesTags: LIST,
    }),
    /** The staff number the next account will get (FR-M13-02a); moves on with each one made. */
    nextBadge: builder.query<string, void>({
      query: () => "/admin/users/next-badge",
      transformResponse: (r: { badge_number: string }) => r.badge_number,
      providesTags: LIST,
    }),
    createAccount: builder.mutation<AccountCreated, AccountCreate>({
      query: (body) => ({ url: "/admin/users", method: "POST", body }),
      invalidatesTags: LIST,
    }),
    updateAccount: builder.mutation<Account, { id: string; changes: AccountUpdate }>({
      query: ({ id, changes }) => ({ url: `/admin/users/${id}`, method: "PATCH", body: changes }),
      invalidatesTags: LIST,
    }),
    accountAction: builder.mutation<Account, { id: string; action: AccountAction }>({
      query: ({ id, action }) => ({ url: `/admin/users/${id}/${action}`, method: "POST" }),
      invalidatesTags: LIST,
    }),
    /** FR-M13-05: the AI configuration, and whether the running pipeline applied it. */
    aiConfig: builder.query<AIConfig, void>({
      query: () => "/admin/ai-config",
      providesTags: ["AIConfig"],
    }),
    updateAiConfig: builder.mutation<AIConfig, AIConfigUpdate>({
      query: (body) => ({ url: "/admin/ai-config", method: "PATCH", body }),
      invalidatesTags: ["AIConfig"],
    }),
    /** B5: each service's state, the queue, the machine (FR-M13-07). */
    adminHealth: builder.query<Health, void>({
      query: () => "/admin/health",
    }),
    /** FR-M13-08/08a: the newest snapshot and whether evidence is mirrored. */
    backups: builder.query<BackupStatus, void>({
      query: () => "/admin/backups",
    }),
    /** B4: a page of the audit log, newest first (FR-M13-06). */
    auditLogs: builder.query<AuditPage, AuditFilter>({
      query: (filter) => ({ url: "/admin/audit-logs", params: filter }),
      providesTags: ["Audit"],
    }),
    auditActions: builder.query<string[], void>({
      query: () => "/admin/audit-logs/actions",
      providesTags: ["Audit"],
    }),
    /** A new invitation for someone who has not signed in yet; the old link stops working. */
    sendInvitation: builder.mutation<InvitationSent, string>({
      query: (id) => ({ url: `/admin/users/${id}/invitation`, method: "POST" }),
      invalidatesTags: LIST,
    }),
    /** How this server sends email; never its password. */
    emailSetup: builder.query<EmailSetup, void>({
      query: () => "/admin/email",
    }),
    /** A test email to the administrator's own address. */
    sendTestEmail: builder.mutation<EmailTestResult, void>({
      query: () => ({ url: "/admin/email/test", method: "POST" }),
    }),
    setAccountPassword: builder.mutation<Account, { id: string; password: string }>({
      query: ({ id, password }) => ({
        url: `/admin/users/${id}/password`,
        method: "POST",
        body: { password },
      }),
      invalidatesTags: LIST,
    }),
  }),
});

export const {
  useAccountsQuery,
  useAdminHealthQuery,
  useAuditActionsQuery,
  useAuditLogsQuery,
  useBackupsQuery,
  useAiConfigQuery,
  useUpdateAiConfigMutation,
  useNextBadgeQuery,
  useCreateAccountMutation,
  useUpdateAccountMutation,
  useAccountActionMutation,
  useSetAccountPasswordMutation,
  useSendInvitationMutation,
  useEmailSetupQuery,
  useSendTestEmailMutation,
} = adminApi;

export { refusal } from "@/store/refusal";
