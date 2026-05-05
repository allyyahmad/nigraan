import { io, Socket } from 'socket.io-client';

/**
 * Socket.IO client singleton.
 *
 * At the 30% milestone the connection is opened lazily and is harmless if
 * no server is running — it will retry silently. Real event wiring lands
 * in milestone 2 alongside the FastAPI Socket.IO server.
 */
let socket: Socket | null = null;

export function getSocket(): Socket {
  if (!socket) {
    const url = import.meta.env.VITE_SOCKET_URL ?? 'http://localhost:8000';
    socket = io(url, {
      autoConnect: false,
      reconnection: true,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 10000,
    });
  }
  return socket;
}

export function connectSocket(token: string | null) {
  const s = getSocket();
  if (token) s.auth = { token };
  if (!s.connected) s.connect();
}

export function disconnectSocket() {
  if (socket?.connected) socket.disconnect();
}
