# Nigraan Mobile

Field guard mobile app for Module M11.

## Run

```bash
npm install
npx expo start
```

Open the QR code in Expo Go. For a browser smoke test:

```bash
npm run web
```

## Demo Login

```text
guard@nigraan.io
guard123
```

## Smoke Test Flow

1. Login as the guard.
2. On Home, confirm an active `Robbery` assignment appears.
3. Open the active assignment.
4. Tap `EN ROUTE - ACKNOWLEDGE`.
5. Tap `MARK ON SCENE`.
6. Tap `RESOLVE INCIDENT`.
7. Open the `PANIC` tab and send a panic alert.
8. Open Settings and confirm the offline queue count is visible.

## Current 30% Milestone Notes

- API calls are mocked in `lib/api.ts`.
- Mock incidents live in `lib/mocks.ts`.
- Guard transitions follow the canonical state machine:
  `DISPATCHED -> ACKNOWLEDGED -> ON_SCENE -> RESOLVED`.
- The native app uses `react-native-maps`; Expo web uses the fallback
  `components/IncidentMap.tsx` panel so browser smoke tests can run.
