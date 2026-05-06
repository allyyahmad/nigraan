import cctv1 from "@/assets/cctv-1.jpg";
import cctv2 from "@/assets/cctv-2.jpg";
import cctv3 from "@/assets/cctv-3.jpg";
import cctv4 from "@/assets/cctv-4.jpg";
import cctv5 from "@/assets/cctv-5.jpg";
import cctv6 from "@/assets/cctv-6.jpg";
import cctv7 from "@/assets/cctv-7.jpg";
import cctv8 from "@/assets/cctv-8.jpg";

export type CameraStatus = "online" | "offline" | "degraded";

export interface Camera {
  id: string;
  name: string;
  zone: string;
  status: CameraStatus;
  fps: number;
  droppedPct: number;
  lastFrameAt: string; // ISO
  thumbnail: string;
  streamUrl?: string;
  /** Position on the site map SVG (viewBox 800x450). */
  mapX?: number;
  mapY?: number;
}

// Public HLS test streams used while the on-prem RTSP→HLS gateway is stubbed.
const HLS_A = "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8";
const HLS_B = "https://devstreaming-cdn.apple.com/videos/streaming/examples/img_bipbop_adv_example_fmp4/master.m3u8";

export const cameras: Camera[] = [
  { id: "CAM-01", name: "Parking Lot North", zone: "Zone G-9", status: "online", fps: 24, droppedPct: 0.4, lastFrameAt: new Date().toISOString(), thumbnail: cctv1, streamUrl: HLS_A, mapX: 140, mapY: 90 },
  { id: "CAM-02", name: "Lobby Area", zone: "Zone G-9", status: "online", fps: 25, droppedPct: 0.1, lastFrameAt: new Date().toISOString(), thumbnail: cctv2, streamUrl: HLS_B, mapX: 320, mapY: 200 },
  { id: "CAM-03", name: "Street Intersection", zone: "Zone G-10", status: "degraded", fps: 14, droppedPct: 6.8, lastFrameAt: new Date().toISOString(), thumbnail: cctv3, streamUrl: HLS_A, mapX: 640, mapY: 110 },
  { id: "CAM-04", name: "Warehouse North", zone: "Zone F-8", status: "online", fps: 25, droppedPct: 0.0, lastFrameAt: new Date().toISOString(), thumbnail: cctv4, streamUrl: HLS_B, mapX: 550, mapY: 320 },
  { id: "CAM-05", name: "Office Corridor", zone: "Zone G-9", status: "online", fps: 24, droppedPct: 0.3, lastFrameAt: new Date().toISOString(), thumbnail: cctv5, streamUrl: HLS_A, mapX: 380, mapY: 280 },
  { id: "CAM-06", name: "ATM Vestibule", zone: "Zone G-10", status: "online", fps: 25, droppedPct: 0.2, lastFrameAt: new Date().toISOString(), thumbnail: cctv6, streamUrl: HLS_B, mapX: 660, mapY: 220 },
  { id: "CAM-07", name: "Mall Entrance", zone: "Zone H-8", status: "offline", fps: 0, droppedPct: 100, lastFrameAt: new Date(Date.now() - 4 * 60 * 1000).toISOString(), thumbnail: cctv7, mapX: 200, mapY: 350 },
  { id: "CAM-08", name: "Apartment Gate", zone: "Zone F-7", status: "online", fps: 24, droppedPct: 0.5, lastFrameAt: new Date().toISOString(), thumbnail: cctv8, streamUrl: HLS_A, mapX: 480, mapY: 400 },
];

export type AlertPriority = "HIGH" | "MEDIUM" | "LOW";
export type AlertStatus = "PENDING" | "VERIFIED" | "FALSE_POSITIVE";
export type CrimeType =
  | "FIGHTING"
  | "ROBBERY"
  | "CROWD_PANIC"
  | "VANDALISM"
  | "WEAPON"
  | "TRESPASSING";

export interface Alert {
  id: string;
  cameraId: string;
  cameraName: string;
  zone: string;
  crimeType: CrimeType;
  confidence: number;
  priority: AlertPriority;
  status: AlertStatus;
  createdAt: string;
  thumbnail: string;
}

const now = Date.now();

export const initialAlerts: Alert[] = [
  {
    id: "INC-2024-00847",
    cameraId: "CAM-04",
    cameraName: "Warehouse North",
    zone: "Zone F-8",
    crimeType: "FIGHTING",
    confidence: 0.92,
    priority: "HIGH",
    status: "PENDING",
    createdAt: new Date(now - 34 * 1000).toISOString(),
    thumbnail: cctv4,
  },
  {
    id: "INC-2024-00846",
    cameraId: "CAM-06",
    cameraName: "ATM Vestibule",
    zone: "Zone G-10",
    crimeType: "ROBBERY",
    confidence: 0.91,
    priority: "HIGH",
    status: "PENDING",
    createdAt: new Date(now - 2 * 60 * 1000).toISOString(),
    thumbnail: cctv6,
  },
  {
    id: "INC-2024-00845",
    cameraId: "CAM-03",
    cameraName: "Street Intersection",
    zone: "Zone G-10",
    crimeType: "CROWD_PANIC",
    confidence: 0.78,
    priority: "MEDIUM",
    status: "PENDING",
    createdAt: new Date(now - 5 * 60 * 1000).toISOString(),
    thumbnail: cctv3,
  },
  {
    id: "INC-2024-00844",
    cameraId: "CAM-01",
    cameraName: "Parking Lot North",
    zone: "Zone G-9",
    crimeType: "VANDALISM",
    confidence: 0.66,
    priority: "MEDIUM",
    status: "PENDING",
    createdAt: new Date(now - 9 * 60 * 1000).toISOString(),
    thumbnail: cctv1,
  },
];

export interface TrailSighting {
  cameraId: string;
  cameraName: string;
  timestamp: string;
  thumbnail: string;
  gapMinutes?: number;
}

export const personTrail = {
  personId: "PERSON-0047",
  sightings: [
    { cameraId: "CAM-04", cameraName: "Warehouse North", timestamp: new Date(now - 9 * 60 * 1000).toISOString(), thumbnail: cctv4 },
    { cameraId: "CAM-05", cameraName: "Office Corridor", timestamp: new Date(now - 7 * 60 * 1000).toISOString(), thumbnail: cctv5, gapMinutes: 2 },
    { cameraId: "CAM-02", cameraName: "Lobby Area", timestamp: new Date(now - 4 * 60 * 1000).toISOString(), thumbnail: cctv2, gapMinutes: 3 },
    { cameraId: "CAM-01", cameraName: "Parking Lot North", timestamp: new Date(now - 30 * 1000).toISOString(), thumbnail: cctv1, gapMinutes: 3.5 },
  ] as TrailSighting[],
};

export const operator = {
  name: "Officer J. Mitchell",
  badge: "OP-204",
  email: "j.mitchell@nigraan.io",
  role: "Surveillance Operator",
  shift: "Night Shift · 22:00 – 06:00",
  lastLogin: "2026-04-23 21:58 PKT",
};