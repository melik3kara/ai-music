# Music Perception Experiment

A static web application for a psychology music perception experiment, designed to be hosted on Prolific. Participants listen to songs and rate them on various dimensions. All data is saved to Google Sheets.

## Project Structure

```
ai-music/
├── index.html                  # The entire experiment (single file)
├── human_playlist_songs/       # Human-composed song MP3s (30 songs)
│   ├── Blues_Cullah_...mp3
│   ├── Classical_...mp3
│   └── ...
├── ai_songs/                   # AI-generated songs (add when available)
├── google-apps-script.js       # Copy this into Google Apps Script
└── README.md
```

## Experiment Flow

1. **Informed Consent** — participant agrees to participate
2. **Instructions** — quiet environment, headphones, etc.
3. **Pre-Test Questionnaires:**
   - Demographics (age, gender, education, occupation, countries)
   - Music Genre Preferences (14 genres, 7-point Likert)
   - Music Listening Functions (7 items, 5-point Likert)
   - Baseline Valence & Arousal (VAS sliders, 1–100)
4. **Quiet Environment Confirmation** — checkbox gate
5. **Song Trials** — 30 songs in randomized order, each with 5 VAS rating questions
6. **End Screen** — data submitted, thank you message

## Setup Instructions

### Step 1: Connect Google Sheets (Required)

The experiment saves data to Google Sheets via a free Google Apps Script web app. Here's how to set it up:

#### 1a. Open your Google Sheet

Open your spreadsheet:
https://docs.google.com/spreadsheets/d/1olSccnXMKfBjfUvMxH9tHGn8c2TGaKbVBNA8rdjeZ58/

#### 1b. Open Apps Script

- In your Google Sheet, go to **Extensions > Apps Script**
- This opens the Apps Script editor in a new tab
- Delete any default code in the editor

#### 1c. Paste the Apps Script Code

Copy the entire contents of `google-apps-script.js` (included in this repo) and paste it into the Apps Script editor.

#### 1d. Deploy as Web App

1. Click **Deploy > New deployment**
2. Click the gear icon next to "Select type" and choose **Web app**
3. Set the following:
   - **Description:** "Music Experiment Data Collector"
   - **Execute as:** "Me" (your Google account)
   - **Who has access:** "Anyone"
4. Click **Deploy**
5. **Authorize** when prompted (click through the "unsafe app" warning — this is your own script)
6. Copy the **Web app URL** — it looks like:
   ```
   https://script.google.com/macros/s/AKfycbx.../exec
   ```

#### 1e. Paste the URL into index.html

Open `index.html` and find the CONFIG block at the top of the `<script>` section:

```js
const CONFIG = {
  APPS_SCRIPT_URL: "YOUR_APPS_SCRIPT_WEB_APP_URL_HERE",
  ...
};
```

Replace `YOUR_APPS_SCRIPT_WEB_APP_URL_HERE` with the URL you copied.

#### 1f. Test It

Open `index.html` in a browser, complete the experiment (or just the first few steps), and check your Google Sheet — a new row should appear.

### Step 2: Host the Site

You need static file hosting that can serve HTML + MP3 files. Options:

**GitHub Pages (free):**
1. Push this repo to GitHub
2. Go to Settings > Pages > Source: main branch
3. Your experiment will be at `https://yourusername.github.io/ai-music/`

**Netlify (free):**
1. Drag & drop the folder at netlify.com/drop
2. Get a URL like `https://random-name.netlify.app`

**Important:** The MP3 files are large. GitHub Pages has a 1GB repo limit. If your songs exceed this, consider hosting the MP3s elsewhere (e.g., a cloud storage bucket) and updating the paths in the `SONGS` array.

### Step 3: Set Up on Prolific

1. Create a new study on Prolific
2. Set the study URL to your hosted site with the Prolific parameter:
   ```
   https://your-site.com/index.html?PROLIFIC_PID={{%PROLIFIC_PID%}}
   ```
   Prolific will auto-replace `{{%PROLIFIC_PID%}}` with each participant's ID.
3. Set the completion URL in Prolific (participants see this after the experiment ends)

### Step 4: Add AI Songs (When Available)

1. Place AI song MP3 files in an `ai_songs/` folder
2. Open `index.html` and add them to the `SONGS` array:
   ```js
   const SONGS = [
     // ... existing human songs ...
     // AI songs
     "ai_songs/AI_Blues_SongName.mp3",
     "ai_songs/AI_Classical_SongName.mp3",
   ];
   ```
3. Re-deploy your site

## Data Format

Each participant generates one row in Google Sheets with these columns:

| Column(s) | Description |
|---|---|
| Timestamp | ISO 8601 submission time |
| Prolific_PID | Participant ID from Prolific URL |
| Age, Gender, Education, Occupation, Country_Residence, Country_Origin | Demographics |
| Genre_Classical ... Genre_Soundtracks | 14 genre preference ratings (1–7) |
| Function_1 ... Function_7 | 7 music listening function ratings (1–5) |
| Baseline_Valence, Baseline_Arousal | Pre-experiment mood (1–100) |
| Song1_File, Song1_Familiarity, Song1_Liking, Song1_Preference, Song1_ListenAgain, Song1_Uniqueness | Per-song data (repeated for all songs) |

## Configuration

All configurable values are in the `CONFIG` block at the top of the `<script>` in `index.html`:

```js
const CONFIG = {
  APPS_SCRIPT_URL: "https://script.google.com/macros/s/.../exec",
  GOOGLE_SHEETS_ID: "1olSccnXMKfBjfUvMxH9tHGn8c2TGaKbVBNA8rdjeZ58",
};
```

Song filenames are in the `SONGS` array directly below CONFIG.

## Troubleshooting

- **"Submission failed"** — Check that your Apps Script is deployed and the URL is correct in CONFIG. Open browser DevTools (F12 > Console) for details.
- **Songs not playing** — Verify MP3 files are in the correct folder relative to `index.html` and that file names match exactly (including spaces).
- **CORS errors** — Google Apps Script handles CORS automatically. If you see CORS errors, your Apps Script URL may be wrong.
- **Prolific PID is "UNKNOWN"** — The URL must include `?PROLIFIC_PID=xxx`. Prolific adds this automatically when configured correctly.
