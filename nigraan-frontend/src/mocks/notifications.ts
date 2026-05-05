/**
 * Mock notification store for the operator dashboard.
 *
 * Milestone-2: replace this module with RTK Query endpoints against
 * GET /notifications, PATCH /notifications/mark-all-read, DELETE /notifications.
 * Socket.IO event `notification:created` will invalidate the cache tag.
 */

export interface MockNotification {
  id: string;
  title: string;
  body: string | null;
  type: string;
  read: boolean;
  created_at: string;
}

const seed: MockNotification[] = [
  {
    id: "n1",
    title: "AI Pipeline online",
    body: "All 8 RTSP streams ingesting at nominal frame rate.",
    type: "info",
    read: false,
    created_at: new Date(Date.now() - 6 * 60_000).toISOString(),
  },
  {
    id: "n2",
    title: "CAM-07 offline",
    body: "Mall Entrance lost signal 4 minutes ago. Auto-reconnect retrying.",
    type: "warning",
    read: false,
    created_at: new Date(Date.now() - 4 * 60_000).toISOString(),
  },
];

let store: MockNotification[] = [...seed];

export const mockNotifications = {
  list(): MockNotification[] {
    return store;
  },
  markAllRead() {
    store = store.map((n) => ({ ...n, read: true }));
  },
  clear() {
    store = [];
  },
};
