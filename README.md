# Video Uploader
<div align="center">

  <img src="https://img.shields.io/badge/platform-Windows-0f6cbd"/>
  <img src="https://img.shields.io/badge/python-3.10%2B-0f6cbd"/>
  <img src="https://img.shields.io/badge/license-GPL--3.0-0f6cbd"/>

</div>

Lightweight **Windows** program that uploads a folder of mp4 videos to YouTube as **private** videos. Select a folder, press Upload All, and it works through the list. Videos that are done get a green check mark and are skipped next time.

## ⬇️ Download
### [Releases](../../releases)

Download the zip, unzip it, and open `Video Uploader.exe`. Keep the `libs` folder next to it. Before your first upload, follow the [Google Cloud setup](#-google-cloud-setup) below.

## 📷 Screenshots
| Light Mode | Dark Mode |
| --- | --- |
| ![Video Uploader in light mode](readme_assets/light.png) | ![Video Uploader in dark mode](readme_assets/dark.png) |

## 🔑 Google Cloud Setup
YouTube only accepts uploads from a registered app, so you need your own free sign-in file. You do this once, and it takes about 10 minutes.

1. Go to [console.cloud.google.com](https://console.cloud.google.com) and create a new project. Any name is fine.
2. Search for **YouTube Data API v3** at the top, open it, and click **Enable**.
3. Open **Google Auth Platform** from the menu and click **Get started**. Fill in a name and your email address, and choose **External** as the audience.
4. Only if your YouTube account is not the one that created this project: go to **Audience** and add it under **Test users**. If Google says "Ineligible accounts not added" for your own account, skip this step.
5. Go to **Clients**, click **Create client**, and choose **Desktop app**.
6. Click **Download JSON** right away. Google may not show the secret again later.
7. In Video Uploader, press **Upload All** and select that file when it asks for it. ⚠️ Never share this JSON file or put it on GitHub.
8. Your browser opens so you can sign in. Google warns that the app isn't verified. That is expected, because it is your own app: click **Continue**.



## ❔ FAQ
**1. Can other people see my videos?**
 - No. Every video is uploaded as private, so only you can see it. You can change that per video in YouTube Studio.

**2. How many videos can I upload per day?**
 - By default, Google allows 100 uploads per project per day, and YouTube can set a lower limit for your channel. When a limit is reached the program stops. Press Upload All again the next day to continue.

**3. Why do I have to sign in again after a week?**
 - Google ends the sign-in after 7 days for apps that are in testing.

**4. Windows SmartScreen shows a warning**
 - The program isn't signed, because a certificate costs money. Click **More info** and **Run anyway**, or build it yourself with the steps below.

**5. Does it change or delete my video files?**
 - Only if you ask it to. The red button moves an uploaded video to the Recycle Bin. YouTube compresses videos, so keep the originals of anything important.

## 🐛 Troubleshooting
| Problem | Cause | Fix |
|---------|-------|-----|
| "This is not the right file" | The client has the wrong type | Create a new client of type **Desktop app** |
| Google says access is blocked | Your account is not a test user | Add it under **Audience** > **Test users** |
| "YouTube refused the upload" | The API is not enabled | Enable **YouTube Data API v3** in your project |
| A video shows **Failed** | The file is empty, or YouTube rejected it | Right-click it and choose **Why did this fail?** |
| An uploaded video shows **Not uploaded** | The file was moved or renamed | The program recognizes videos by their location |

Your sign-in, settings and list of finished uploads are stored in `%LOCALAPPDATA%\Video Uploader`.

**Shortcuts:** Ctrl and + or - changes the text size, Ctrl F searches, F5 refreshes.

## 🛠️ Building from Source
You need Windows and [Python](https://www.python.org/downloads/) 3.10 to 3.13.

#### Clone the repo
```
git clone https://github.com/Jesper-Steevels/video-uploader-for-youtube.git
cd video-uploader-for-youtube
```
#### Install the packages
`python -m pip install -r requirements.txt pyinstaller`
#### Run
`python main.py`
#### Build the exe
`python -m PyInstaller "Video Uploader.spec"`

Output: `dist/Video Uploader/`

## 🔽 Disclaimer
- Completely vibecoded!!!
- This project is not affiliated with or endorsed by YouTube or Google.
- Built with [Qt for Python](https://doc.qt.io/qtforpython/), [PyAV](https://github.com/PyAV-Org/PyAV) and FFmpeg. Icons: [Fluent UI System Icons](https://github.com/microsoft/fluentui-system-icons) (MIT). Font: [Inter](https://github.com/rsms/inter) (OFL).
- Sample photos in the screenshots come from [scikit-image](https://github.com/scikit-image/scikit-image).

## 📄 License
[GPL-3.0](LICENSE)
