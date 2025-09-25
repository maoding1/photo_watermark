Photo Watermark GUI
====================

This folder contains the Windows 64-bit standalone build of the Photo Watermark desktop application.

Files
-----
- photo-watermark-win64.exe — one-file executable built with PyInstaller.

Usage
-----
Double-click the EXE to launch the application. No additional dependencies are required. If Windows SmartScreen warns you about an unknown publisher, choose "More info" and run anyway.

Troubleshooting
---------------
- The app stores templates and logs under `%USERPROFILE%\.photo_watermark`. Delete this folder to reset defaults.
- For high-DPI screens, you can adjust scaling through Windows display settings if UI elements appear too large or small.
