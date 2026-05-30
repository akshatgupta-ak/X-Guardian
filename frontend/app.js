// ═══════════════════════════════════════════════════════════
//  X-Guardian — app.js
//  FIX: Canvas double-buffer (no flicker), camera tab panel
// ═══════════════════════════════════════════════════════════

const HOST = window.location.hostname || "localhost";
const API  = `http://${HOST}:8000`;
const ACCESS_KEY = "X-GUARDIAN-2026";

// ── CANVAS SETUP (replaces <img> — zero flicker) ──────────
const canvas = document.getElementById('feed-canvas');
const ctx    = canvas.getContext('2d');

// Off-screen image — draw to canvas only when fully loaded
const frameImg = new Image();
let   pendingFrame = null;
let   isDrawing    = false;

frameImg.onload = () => {
    // Resize canvas to match stream resolution once
    if (canvas.width !== frameImg.naturalWidth) {
        canvas.width  = frameImg.naturalWidth  || 800;
        canvas.height = frameImg.naturalHeight || 450;
    }
    ctx.drawImage(frameImg, 0, 0, canvas.width, canvas.height);
    isDrawing = false;

    // If a newer frame arrived while we were drawing, use it now
    if (pendingFrame) {
        const next = pendingFrame;
        pendingFrame = null;
        loadFrame(next);
    }
};

function loadFrame(b64) {
    if (isDrawing) {
        pendingFrame = b64;   // queue latest, discard older ones
        return;
    }
    isDrawing  = true;
    frameImg.src = `data:image/jpeg;base64,${b64}`;
}

// ── WEBSOCKET ─────────────────────────────────────────────
const ws = new WebSocket(`ws://${HOST}:8000/ws/events?access_key=${ACCESS_KEY}`);

const FPS_CAP      = 20;
const FRAME_INTERVAL = 1000 / FPS_CAP;
let   lastRender   = 0;

ws.onmessage = (event) => {
    const now = performance.now();
    const payload = JSON.parse(event.data);

    if (payload.error === "ACCESS_DENIED") { alert(payload.msg); return; }
    if (payload.error === "CAMERA_OFFLINE") {
        document.getElementById('active-detections').innerText = "⚠ Camera Offline";
        return;
    }

    // Throttle render to FPS_CAP
    if (now - lastRender < FRAME_INTERVAL) return;
    lastRender = now;

    if (payload.image) loadFrame(payload.image);

    // Update camera source label in nav
    if (payload.camera_source !== undefined) {
        const lbl = document.getElementById('cam-source-label');
        const cur = document.getElementById('cur-cam-src');
        if (lbl) lbl.innerText = `CAM:${payload.camera_source}`;
        if (cur) cur.innerText = payload.camera_source;
    }

    if (payload.camera_stable !== undefined) {
        const stabEl = document.getElementById('stability-status');
        const banner = document.getElementById('unstable-banner');
        if (stabEl) {
            stabEl.innerText = `STABILITY: ${payload.camera_stable ? 'STABLE' : 'UNSTABLE'} (${payload.camera_shake_level.toFixed(2)}px)`;
            stabEl.style.color = payload.camera_stable ? '#00ff88' : '#ff0055';
        }
        if (banner) {
            banner.style.display = payload.camera_stable ? 'none' : 'flex';
        }
    }

    if (payload.enable_eis !== undefined) {
        eisActive = payload.enable_eis;
        updateEisButtonState();
    }

    if (payload.events)  handleEvents(payload.events, payload.detections);
    if (payload.health)  updateHealth(payload.health);
    if (payload.detections) updateDetectionHUD(payload.detections);
};

ws.onclose = () => {
    document.getElementById('active-detections').innerText = "⚠ CONNECTION LOST";
};

// ── EVENT HANDLER ─────────────────────────────────────────
function handleEvents(events, detections) {
    events.forEach(ev => addEventLog(ev));

    const isHigh = events.some(e => e.severity === 'HIGH');
    const panel  = document.getElementById('target-id-panel');
    const cross  = document.getElementById('hud-crosshair');
    const secLvl = document.getElementById('security-level');

    // Highlight wanted criminal detection & fire alert notification
    const criminalDet = (detections || []).find(d => d.person_info && d.person_info.status === 'CRIMINAL');
    if (criminalDet) {
        triggerCriminalAlert(criminalDet.person_info.name || "Unknown Wanted Subject");
    } else {
        const criminalEv = events.find(e => e.person_status === 'CRIMINAL' || (e.event && e.event.startsWith && e.event.startsWith('CRIMINAL')));
        if (criminalEv) {
            triggerCriminalAlert(criminalEv.person_name || "Unknown Wanted Subject");
        }
    }

    // Find the first person detection in detections to show in target panel
    const personDet = (detections || []).find(d => d.person_info);

    if (personDet) {
        panel.style.display = 'block';
        const info = personDet.person_info;
        const name = info.name || "Unknown";
        const status = info.status || "UNKNOWN";

        let statusColor = "#ffaa00"; // UNKNOWN
        if (status === "KNOWN") statusColor = "#00ff88";
        else if (status === "CRIMINAL") statusColor = "#ff0055";

        panel.innerHTML = `TARGET ID: <span style="color:#ffffff; font-weight:bold;">${name.toUpperCase()}</span> &nbsp;|&nbsp; STATUS: <span style="color:${statusColor}; font-weight:bold; letter-spacing:1px; text-shadow:0 0 8px ${statusColor}44;">${status}</span>`;
        panel.style.borderLeftColor = statusColor;
        panel.style.borderLeftWidth = "4px";
    } else if (events.length > 0) {
        panel.style.display = 'block';
        const ev = events[0];
        const name = ev.person_name || "Unknown";
        const status = ev.person_status || "UNKNOWN";

        let statusColor = "#ffaa00"; // UNKNOWN
        if (status === "KNOWN") statusColor = "#00ff88";
        else if (status === "CRIMINAL") statusColor = "#ff0055";

        panel.innerHTML = `TARGET ID: <span style="color:#ffffff; font-weight:bold;">${name.toUpperCase()}</span> &nbsp;|&nbsp; STATUS: <span style="color:${statusColor}; font-weight:bold; letter-spacing:1px; text-shadow:0 0 8px ${statusColor}44;">${status}</span>`;
        panel.style.borderLeftColor = statusColor;
        panel.style.borderLeftWidth = "4px";
    } else {
        panel.style.display = 'none';
    }

    if (isHigh) {
        cross.style.borderColor  = '#ff0055';
        cross.style.transform    = 'translate(-50%,-50%) scale(1.3)';
        secLvl.innerText         = 'ALERT';
        secLvl.style.color       = '#ff0055';
        clearTimeout(window._alertTimeout);
        window._alertTimeout = setTimeout(() => {
            secLvl.innerText   = 'SECURE';
            secLvl.style.color = '#00ff00';
            cross.style.borderColor = 'rgba(0,255,136,0.3)';
            cross.style.transform   = 'translate(-50%,-50%) scale(1)';
        }, 5000);
    }
}

// ── HEALTH BAR ────────────────────────────────────────────
function updateHealth(h) {
    setBar('bar-l1','stat-l1-val', h.l1_threshold,  h.l1_threshold > 0.6 ? '#ffaa00' : '#00ff88');
    setBar('bar-l3','stat-l3-val', h.l3_sensitivity, '#00ff88');
    const modeEl = document.getElementById('stat-mode');
    modeEl.innerText    = h.adaptation_mode || 'STABLE';
    modeEl.style.color  = h.adaptation_mode === 'ACTIVE' ? '#ff0055' : '#00ff88';
    document.getElementById('bar-l2').style.background = h.adaptation_mode === 'ACTIVE' ? '#ff0055' : '#00ff88';
    document.getElementById('stat-breaches').innerText = h.breach_count || 0;
    if (h.cpu_usage !== undefined) {
        document.getElementById('metric-cpu').innerText = h.cpu_usage;
        document.getElementById('metric-ram').innerText = h.ram_usage;
        document.getElementById('metric-ai').innerText  = h.ai_latency;
    }
}

function setBar(barId, valId, value, color) {
    const bar = document.getElementById(barId);
    const val = document.getElementById(valId);
    if (!bar || !val || value == null) return;
    val.innerText = value;
    bar.style.width      = `${Math.min(value * 100, 100)}%`;
    bar.style.background = color;
}

// ── DETECTION HUD ─────────────────────────────────────────
function updateDetectionHUD(detections) {
    const known    = detections.filter(d => d.person_info && d.person_info.status === 'KNOWN').length;
    const criminal = detections.filter(d => d.person_info && d.person_info.status === 'CRIMINAL').length;
    const unknown  = detections.filter(d => (d.person_info && d.person_info.status === 'UNKNOWN') || ['Unknown', 'person'].includes(d.label)).length;
    const total    = detections.length;

    if (total > 0) {
        document.getElementById('active-detections').innerHTML = 
            `<span style="color:#ffffff; font-weight:bold; text-shadow: 0 0 10px rgba(255,255,255,0.2);">👥 TOTAL: ${total}</span> &nbsp;&nbsp;|&nbsp;&nbsp; ` +
            `<span style="color:#00ff88; font-weight:bold; text-shadow: 0 0 10px rgba(0,255,136,0.2);">🟢 KNOWN: ${known}</span> &nbsp;&nbsp;|&nbsp;&nbsp; ` +
            `<span style="color:#ffaa00; font-weight:bold; text-shadow: 0 0 10px rgba(255,170,0,0.2);">🟡 UNKNOWN: ${unknown}</span> &nbsp;&nbsp;|&nbsp;&nbsp; ` +
            `<span style="color:#ff0055; font-weight:bold; text-shadow: 0 0 10px rgba(255,0,85,0.2);">🔴 CRIMINAL: ${criminal}</span>`;
    } else {
        document.getElementById('active-detections').innerText = 'Scanning...';
    }
}

// ── EVENT LOG ─────────────────────────────────────────────
const logEl = document.getElementById('event-log');
function addEventLog(ev) {
    const first = logEl.firstElementChild;
    if (first && first.innerText.includes(ev.event)) return;
    const d = document.createElement('div');
    d.className = `event-item ${(ev.severity || '').toLowerCase()}`;
    d.innerText = `[${new Date().toLocaleTimeString()}] ${ev.event}: ${ev.details || ''}`;
    logEl.insertBefore(d, logEl.firstChild);
    while (logEl.children.length > 40) logEl.removeChild(logEl.lastChild);
}

// ── SYSTEM TIME ───────────────────────────────────────────
setInterval(() => {
    document.getElementById('system-time').innerText =
        `LIVE FEED — CAMERA ${document.getElementById('cur-cam-src')?.innerText || '0'} | ${new Date().toLocaleTimeString()}`;
}, 1000);

// ── CAMERA PANEL ──────────────────────────────────────────
function toggleCamPanel() {
    const p = document.getElementById('cam-panel');
    p.classList.toggle('open');
}

// Close panel when clicking outside
document.addEventListener('click', (e) => {
    const panel = document.getElementById('cam-panel');
    const btn   = document.getElementById('cam-tab-btn');
    if (panel.classList.contains('open') && !panel.contains(e.target) && e.target !== btn && !btn.contains(e.target)) {
        panel.classList.remove('open');
    }
});

async function switchCam(source) {
    const msg = document.getElementById('cam-status-msg');
    msg.style.color   = '#888';
    msg.innerText     = `Switching to "${source}"…`;
    try {
        const res  = await fetch(`${API}/api/v1/detection/switch-camera`, {
            method: 'POST', headers: {'Content-Type':'application/json'},
            body: JSON.stringify({ source })
        });
        const data = await res.json();
        if (data.status === 'ok') {
            msg.style.color = '#00ff88';
            msg.innerText   = `✓ Switched to: ${data.source}`;
            document.getElementById('cam-source-label').innerText = `CAM:${data.source}`;
            document.getElementById('cur-cam-src').innerText = data.source;
        } else {
            msg.style.color = '#ff0055';
            msg.innerText   = `✗ ${data.message}`;
        }
    } catch(e) {
        msg.style.color = '#ff0055';
        msg.innerText   = `✗ Failed: ${e.message}`;
    }
}

function switchCamFromInput() {
    const val = document.getElementById('cam-url').value.trim();
    if (val) switchCam(val);
    else document.getElementById('cam-status-msg').innerText = 'Enter a URL first';
}

// ── BUTTONS ───────────────────────────────────────────────
document.getElementById('view-history-btn').addEventListener('click', async () => {
    const r = await fetch(`${API}/api/v1/alerts/history`);
    const d = await r.json();
    alert("── AUDIT TRAIL ──\n\n" + (d.logs?.join('\n') || 'No logs yet.'));
});

document.getElementById('btn-breach').addEventListener('click', () => sendFeedback('BREACH_CONFIRMED'));

let shakeActive = false;
const btnShake = document.getElementById('btn-shake');
if (btnShake) {
    btnShake.addEventListener('click', async () => {
        shakeActive = !shakeActive;
        if (shakeActive) {
            btnShake.style.background = '#ff8800';
            btnShake.style.color = '#fff';
            btnShake.style.borderColor = '#ff8800';
            btnShake.innerText = '⚡ ACTIVE SHAKE';
        } else {
            btnShake.style.background = 'rgba(255,165,0,0.2)';
            btnShake.style.color = 'orange';
            btnShake.style.borderColor = 'orange';
            btnShake.innerText = '⚡ SHAKE CAM';
        }
        await sendFeedback('TOGGLE_SHAKE');
    });
}

let eisActive = false;
const btnEis = document.getElementById('btn-eis');
if (btnEis) {
    btnEis.addEventListener('click', async () => {
        eisActive = !eisActive;
        updateEisButtonState();
        await sendFeedback('TOGGLE_EIS');
    });
}

function updateEisButtonState() {
    if (btnEis) {
        if (eisActive) {
            btnEis.style.background = '#00ff88';
            btnEis.style.color = '#000';
            btnEis.style.borderColor = '#00ff88';
            btnEis.innerText = '🛡️ EIS ACTIVE';
        } else {
            btnEis.style.background = 'rgba(0,255,136,0.1)';
            btnEis.style.color = '#00ff88';
            btnEis.style.borderColor = '#00ff88';
            btnEis.innerText = '🛡️ EIS STABILIZER';
        }
    }
}

document.getElementById('btn-reset').addEventListener('click',  () => {
    shakeActive = false;
    eisActive = false;
    if (btnShake) {
        btnShake.style.background = 'rgba(255,165,0,0.2)';
        btnShake.style.color = 'orange';
        btnShake.style.borderColor = 'orange';
        btnShake.innerText = '⚡ SHAKE CAM';
    }
    updateEisButtonState();
    sendFeedback('RESET');
});

async function sendFeedback(type) {
    await fetch(`${API}/api/v1/security/feedback`, {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({ type })
    });
}

// ── PREMIUM SECURITY ALERTS FOR CRIMINALS ──────────────────
// Ask for Desktop Notification Permission
if (window.Notification && Notification.permission !== "granted") {
    Notification.requestPermission();
}

let lastAlertTime = 0;
let alarmInterval = null;

function playAlarmSound() {
    try {
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        
        // Siren sound: Alternating dual frequency
        const playOsc = (freq1, freq2) => {
            const osc = audioCtx.createOscillator();
            const gain = audioCtx.createGain();
            
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            
            osc.type = 'sawtooth';
            osc.frequency.setValueAtTime(freq1, audioCtx.currentTime);
            osc.frequency.linearRampToValueAtTime(freq2, audioCtx.currentTime + 0.4);
            
            gain.gain.setValueAtTime(0.2, audioCtx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + 0.4);
            
            osc.start();
            osc.stop(audioCtx.currentTime + 0.4);
        };
        
        playOsc(600, 900);
        setTimeout(() => playOsc(900, 600), 200);
    } catch(e) {
        console.error("Audio Context playback failed:", e);
    }
}

function triggerCriminalAlert(name) {
    const now = Date.now();
    
    // Play alert audio sirens every 1 second when active
    if (!alarmInterval) {
        playAlarmSound();
        alarmInterval = setInterval(playAlarmSound, 1000);
    }

    // Rate limit HTML5 Desktop and UI Toast triggers to once every 10 seconds
    if (now - lastAlertTime < 10000) return;
    lastAlertTime = now;

    // 1. Send HTML5 Desktop Notification
    if (window.Notification && Notification.permission === "granted") {
        new Notification("🚨 CRITICAL ALERT: CRIMINAL SPOTTED!", {
            body: `Target '${name}' has been spotted by camera! Immediate security intervention required.`,
            requireInteraction: true
        });
    }

    // 2. Render Gorgeous Neon Flashing Toast Overlay on Dashboard
    showCriminalToastUI(name);
}

function showCriminalToastUI(name) {
    // Check if toast already exists
    if (document.getElementById('criminal-emergency-toast')) return;

    // Inject alert animations keyframes
    if (!document.getElementById('criminal-alert-styles')) {
        const styles = document.createElement('style');
        styles.id = 'criminal-alert-styles';
        styles.innerHTML = `
            @keyframes slideInRight {
                from { transform: translateX(120%); opacity: 0; }
                to { transform: translateX(0); opacity: 1; }
            }
            @keyframes alertPulseGlow {
                from { box-shadow: 0 0 15px rgba(255, 0, 85, 0.4), inset 0 0 8px rgba(255, 0, 85, 0.2); }
                to { box-shadow: 0 0 35px rgba(255, 0, 85, 0.9), inset 0 0 20px rgba(255, 0, 85, 0.4); }
            }
            @keyframes borderBlink {
                from { border-color: rgba(255, 0, 85, 0.5); }
                to { border-color: rgba(255, 0, 85, 1); }
            }
        `;
        document.head.appendChild(styles);
    }

    const toast = document.createElement('div');
    toast.id = 'criminal-emergency-toast';
    toast.style.cssText = `
        position: fixed;
        top: 85px;
        right: 20px;
        z-index: 10000;
        width: 350px;
        padding: 20px;
        background: rgba(13, 8, 15, 0.95);
        border: 2px solid #ff0055;
        border-radius: 12px;
        font-family: 'Inter', sans-serif;
        color: #fff;
        box-shadow: 0 0 25px rgba(255, 0, 85, 0.5);
        animation: slideInRight 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275), alertPulseGlow 1.2s infinite alternate, borderBlink 0.4s infinite alternate;
        backdrop-filter: blur(10px);
    `;

    toast.innerHTML = `
        <div style="display:flex; align-items:center; gap:12px; margin-bottom:12px;">
            <div style="width:28px; height:28px; background:#ff0055; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:16px; box-shadow:0 0 10px #ff0055;">🚨</div>
            <h4 style="margin:0; color:#ff0055; font-size:12px; font-weight:800; letter-spacing:2px; text-transform:uppercase; text-shadow:0 0 8px rgba(255,0,85,0.4);">Security Emergency</h4>
        </div>
        <p style="margin:0 0 15px 0; font-size:13px; line-height:1.6; color:#e0e0e0;">
            WANTED CRIMINAL SPOTTED:<br>
            <span style="font-size:18px; font-weight:800; color:#ffffff; letter-spacing:1px; display:block; margin-top:5px; text-shadow:0 0 8px rgba(255,255,255,0.3); text-transform:uppercase;">🚨 \${name}</span>
        </p>
        <div style="font-size:10px; color:#888; font-family:monospace; margin-bottom:15px;">SOURCE: CAM_FEED_0 | LAYER: L3_ENFORCED</div>
        <button id="btn-ack-criminal" style="width:100%; padding:10px; background:#ff0055; border:none; border-radius:6px; color:#fff; font-family:monospace; font-size:11px; font-weight:bold; letter-spacing:1px; cursor:pointer; box-shadow:0 4px 15px rgba(255,0,85,0.4); transition:all 0.2s;">
            ACKNOWLEDGE & MUTE ALARM
        </button>
    `;

    document.body.appendChild(toast);

    document.getElementById('btn-ack-criminal').addEventListener('click', () => {
        // Clear alarm interval siren
        if (alarmInterval) {
            clearInterval(alarmInterval);
            alarmInterval = null;
        }
        
        // Fade out toast and remove
        toast.style.transition = 'all 0.3s ease';
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(120%)';
        setTimeout(() => toast.remove(), 300);
        
        // Temporarily calm the security HUD back to secure level
        const secLvl = document.getElementById('security-level');
        if (secLvl) {
            secLvl.innerText = 'SECURE';
            secLvl.style.color = '#00ff00';
        }
    });
}
