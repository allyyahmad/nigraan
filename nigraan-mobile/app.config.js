/**
 * The app's config: `app.json`, plus the two things that differ per team and
 * per machine (deploy/README.md, "Push to the guard app").
 *
 * - The Expo project id, which push addresses are issued for: `eas init`
 *   writes it into app.json's `extra.eas.projectId`, or `EAS_PROJECT_ID` sets it.
 * - `google-services.json`, the Firebase app the installed build reaches FCM
 *   through. Used when the file is present, so Expo Go and a fresh clone,
 *   which have none, still start.
 */

const fs = require("fs");
const path = require("path");

module.exports = ({ config }) => {
  const googleServices = path.join(__dirname, "google-services.json");
  const projectId = process.env.EAS_PROJECT_ID || config.extra?.eas?.projectId;
  return {
    ...config,
    android: {
      ...config.android,
      ...(fs.existsSync(googleServices) ? { googleServicesFile: "./google-services.json" } : {}),
    },
    extra: {
      ...config.extra,
      ...(projectId ? { eas: { ...config.extra?.eas, projectId } } : {}),
    },
  };
};
