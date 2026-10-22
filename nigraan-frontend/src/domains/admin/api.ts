import { baseApi } from "@/store/baseApi";
import type { Account, AccountCreate, AccountUpdate } from "@/types";

/**
 * The administrator's accounts (B2, FR-M13-02). Every change answers with the
 * account as it now is, and refreshes the list.
 */

export type AccountAction = "lock" | "unlock" | "deactivate" | "reactivate";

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
    createAccount: builder.mutation<Account, AccountCreate>({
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
  useNextBadgeQuery,
  useCreateAccountMutation,
  useUpdateAccountMutation,
  useAccountActionMutation,
  useSetAccountPasswordMutation,
} = adminApi;

/** The server's reason for a refusal, which it words for the screen. */
export function refusal(err: unknown, fallback: string): string {
  const detail = (err as { data?: { detail?: unknown } } | undefined)?.data?.detail;
  if (typeof detail === "string") return detail;
  // A schema refusal (422 from validation) arrives as a list; name the field.
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg).replace(/^Value error, /, "");
  return fallback;
}
