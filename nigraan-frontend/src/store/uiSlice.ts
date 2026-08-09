import { createSlice, type PayloadAction } from "@reduxjs/toolkit";

export type CameraGridLayout = "2x2" | "3x3" | "4x4" | "fullscreen";

interface UIState {
  cameraGridLayout: CameraGridLayout;
  alertSoundEnabled: boolean;
  highAlertPopupOpen: boolean;
  notificationsPanelOpen: boolean;
  offlineBannerVisible: boolean;
}

const initialState: UIState = {
  cameraGridLayout: "3x3",
  alertSoundEnabled: true,
  highAlertPopupOpen: false,
  notificationsPanelOpen: false,
  offlineBannerVisible: false,
};

const uiSlice = createSlice({
  name: "ui",
  initialState,
  reducers: {
    setCameraGridLayout(state, action: PayloadAction<CameraGridLayout>) {
      state.cameraGridLayout = action.payload;
    },
    toggleAlertSound(state) {
      state.alertSoundEnabled = !state.alertSoundEnabled;
    },
    setHighAlertPopupOpen(state, action: PayloadAction<boolean>) {
      state.highAlertPopupOpen = action.payload;
    },
    setNotificationsPanelOpen(state, action: PayloadAction<boolean>) {
      state.notificationsPanelOpen = action.payload;
    },
    setOfflineBannerVisible(state, action: PayloadAction<boolean>) {
      state.offlineBannerVisible = action.payload;
    },
  },
});

export const {
  setCameraGridLayout,
  toggleAlertSound,
  setHighAlertPopupOpen,
  setNotificationsPanelOpen,
  setOfflineBannerVisible,
} = uiSlice.actions;
export default uiSlice.reducer;
