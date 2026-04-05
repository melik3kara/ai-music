/**
 * Google Apps Script — Music Experiment Data Collector
 *
 * HOW TO USE:
 * 1. Open your Google Sheet
 * 2. Go to Extensions > Apps Script
 * 3. Delete any existing code and paste this entire file
 * 4. Click Deploy > New deployment > Web app
 *    - Execute as: Me
 *    - Who has access: Anyone
 * 5. Click Deploy, authorize, and copy the web app URL
 * 6. Paste that URL into the CONFIG.APPS_SCRIPT_URL in index.html
 */

// ---- CONFIG ----
// The sheet name where data will be written (must match a tab in your spreadsheet)
var SHEET_NAME = "Music AI Experiment";

// ---- GENRE & FUNCTION LABELS (must match index.html) ----
var GENRES = [
  "Classical", "Blues", "Country", "Dance/Electronica", "Folk",
  "Rap/Hip-Hop", "Soul/Funk", "Religious", "Alternative", "Jazz",
  "Rock", "Pop", "Heavy Metal", "Soundtracks/Theme Songs"
];

var MUSIC_FUNCTIONS = [
  "Function_1", "Function_2", "Function_3", "Function_4",
  "Function_5", "Function_6", "Function_7"
];

/**
 * Handles POST requests from the experiment page.
 */
function doPost(e) {
  try {
    var payload = JSON.parse(e.postData.contents);
    var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SHEET_NAME);

    if (!sheet) {
      return sendJson({ status: "error", message: "Sheet '" + SHEET_NAME + "' not found" });
    }

    // If the sheet is empty, write the header row first
    if (sheet.getLastRow() === 0) {
      var header = buildHeader(payload.trials ? payload.trials.length : 0);
      sheet.appendRow(header);
    }

    // Build data row
    var row = [];

    // Basic fields
    row.push(payload.timestamp || new Date().toISOString());
    row.push(payload.prolificPid || "");
    row.push(payload.age || "");
    row.push(payload.gender || "");
    row.push(payload.education || "");
    row.push(payload.occupation || "");
    row.push(payload.countryResidence || "");
    row.push(payload.countryOrigin || "");

    // Genre ratings (in defined order)
    for (var i = 0; i < GENRES.length; i++) {
      var g = GENRES[i];
      row.push(payload.genres && payload.genres[g] !== undefined ? payload.genres[g] : "");
    }

    // Function ratings (by index)
    for (var j = 0; j < MUSIC_FUNCTIONS.length; j++) {
      row.push(payload.functions && payload.functions[j] !== undefined ? payload.functions[j] : "");
    }

    // Baseline
    row.push(payload.baselineValence || "");
    row.push(payload.baselineArousal || "");

    // Per-song trial data
    if (payload.trials && payload.trials.length > 0) {
      for (var k = 0; k < payload.trials.length; k++) {
        var t = payload.trials[k];
        row.push(t.song || "");
        row.push(t.familiarity || "");
        row.push(t.liking || "");
        row.push(t.preference || "");
        row.push(t.listenAgain || "");
        row.push(t.uniqueness || "");
      }
    }

    sheet.appendRow(row);

    return sendJson({ status: "success", message: "Data saved" });
  } catch (err) {
    return sendJson({ status: "error", message: err.toString() });
  }
}

/**
 * Handles GET requests (for testing — visit the web app URL in browser).
 */
function doGet(e) {
  return sendJson({
    status: "ok",
    message: "Music Experiment Apps Script is running. Use POST to submit data."
  });
}

/**
 * Builds the header row.
 */
function buildHeader(numTrials) {
  var header = [
    "Timestamp", "Prolific_PID",
    "Age", "Gender", "Education", "Occupation", "Country_Residence", "Country_Origin"
  ];

  for (var i = 0; i < GENRES.length; i++) {
    header.push("Genre_" + GENRES[i].replace(/[\/\s]/g, "_"));
  }

  for (var j = 0; j < MUSIC_FUNCTIONS.length; j++) {
    header.push(MUSIC_FUNCTIONS[j]);
  }

  header.push("Baseline_Valence", "Baseline_Arousal");

  for (var k = 0; k < numTrials; k++) {
    var n = k + 1;
    header.push("Song" + n + "_File");
    header.push("Song" + n + "_Familiarity");
    header.push("Song" + n + "_Liking");
    header.push("Song" + n + "_Preference");
    header.push("Song" + n + "_ListenAgain");
    header.push("Song" + n + "_Uniqueness");
  }

  return header;
}

/**
 * Returns a JSON response.
 */
function sendJson(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
