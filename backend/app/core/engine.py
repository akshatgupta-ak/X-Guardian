import time
import datetime
import os
import psutil
from .config import settings

class AdaptiveSecurityEngine:
    def __init__(self):
        # Layer Configuration
        self.layer_config = {
            "L1_min_confidence": settings.CONFIDENCE_THRESHOLD,
            "L2_restricted_labels": ["person", "cell phone", "backpack"],
            "L3_threat_weights": {"person": 1.0, "cell phone": 0.5, "backpack": 0.4},
            "L3_alert_threshold": 0.6
        }
        
        self.cooldowns = {}
        self.breach_history = []
        self.adaptation_active = False
        self.state_file = "adaptive_state.json"
        self._load_state()

    def _load_state(self):
        """Loads persistent security configuration from disk."""
        import json
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r") as f:
                    saved_config = json.load(f)
                    self.layer_config.update(saved_config.get("layer_config", {}))
                    self.adaptation_active = saved_config.get("adaptation_active", False)
                print("MASE Engine: Persistent state loaded.")
            except Exception as e:
                print(f"MASE Engine: Failed to load state: {e}")

    def _save_state(self):
        """Saves current security configuration to disk."""
        import json
        try:
            with open(self.state_file, "w") as f:
                json.dump({
                    "layer_config": self.layer_config,
                    "adaptation_active": self.adaptation_active
                }, f, indent=4)
        except Exception as e:
            print(f"MASE Engine: Failed to save state: {e}")

    def _is_night_mode(self):
        """Checks if the current time falls within the configured Night Mode hours."""
        current_hour = datetime.datetime.now().hour
        if settings.NIGHT_MODE_START > settings.NIGHT_MODE_END:
            return current_hour >= settings.NIGHT_MODE_START or current_hour < settings.NIGHT_MODE_END
        return settings.NIGHT_MODE_START <= current_hour < settings.NIGHT_MODE_END

    def process_detections(self, detections, camera_stable=True, camera_shake_level=0.0):
        """
        Multi-Layer Security Pipeline: L1 -> L2 -> L3
        """
        self.last_camera_stable = camera_stable
        self.last_camera_shake_level = camera_shake_level
        confirmed_events = []
        current_time = time.time()
        night_multiplier = 1.5 if self._is_night_mode() else 1.0

        for det in detections:
            # --- LAYER 1: PERIMETER (Confidence & Signature) ---
            if not self._perimeter_check(det):
                continue

            # --- LAYER 2: CONTEXT (Validation) ---
            if not self._context_check(det):
                continue

            # --- LAYER 3: ENFORCEMENT (Severity & Action) ---
            event = self._enforcement_check(det, night_multiplier)
            if event:
                # Check cooldown to prevent fatigue
                label = det['label']
                if label in self.cooldowns and current_time < self.cooldowns[label]:
                    continue
                
                confirmed_events.append(event)
                # Set cooldown based on severity
                cooldown_val = settings.COOLDOWN_PERSON if event["severity"] == "HIGH" else settings.COOLDOWN_OBJECT
                self.cooldowns[label] = current_time + cooldown_val

        # --- CAMERA STABILITY AUDIT ALERT SYSTEM ---
        if not camera_stable:
            # Check if there are people in the scene who are not identified
            person_detected = any(d.get('label') in ['person', 'Unknown'] for d in detections)
            
            if person_detected:
                # Criminal identification is inhibited due to camera shake/vibration
                alert_key = "camera_instability_identifier_inhibited"
                if alert_key not in self.cooldowns or current_time > self.cooldowns[alert_key]:
                    confirmed_events.append({
                        "event": "Camera Instability Alert",
                        "severity": "HIGH",
                        "details": f"Camera vibration detected (shake level: {camera_shake_level:.2f}px). Unidentified person detected, but facial recognition cannot verify identity due to feed instability.",
                        "layer": "L3_ENFORCED",
                        "person_name": "Unknown (Unstable Feed)",
                        "person_status": "UNKNOWN"
                    })
                    self.cooldowns[alert_key] = current_time + 12  # Cooldown to avoid alert spamming
            else:
                # Camera shake warning (no people present)
                alert_key = "camera_shake_warning"
                if alert_key not in self.cooldowns or current_time > self.cooldowns[alert_key]:
                    confirmed_events.append({
                        "event": "Camera Jitter Warning",
                        "severity": "MEDIUM",
                        "details": f"Camera motion/jitter detected (shake level: {camera_shake_level:.2f}px). Tracking stability degraded.",
                        "layer": "L2_CONTEXT"
                    })
                    self.cooldowns[alert_key] = current_time + 15  # Cooldown

        return confirmed_events

    def _perimeter_check(self, det):
        """Checks if the object is clearly visible and recognized."""
        if det['confidence'] < self.layer_config["L1_min_confidence"]:
            self._log_potential_breach(det, "L1", "Low Confidence Signal")
            return False
        return True

    def _context_check(self, det):
        """Checks if the object is allowed in the current environment context."""
        from .database import get_person_by_name
        
        if det['label'] in ['person', 'Unknown'] or 'person_info' in det:
            # For the demo, we assume we can 'identify' people if confidence > 80%
            # In a real system, this is where Face Recognition would happen.
            # If the camera is unstable, we block this simulated identification to mimic real failure.
            camera_stable = getattr(self, "last_camera_stable", True)
            if 'person_info' not in det and det['confidence'] > 0.8 and camera_stable:
                # We simulate identifying 'Wanted Subject #402'
                person = get_person_by_name('Wanted Subject #402')
                if person:
                    det['person_info'] = {
                        "name": person.get("name"),
                        "status": person.get("status"),
                        "threat_level": person.get("threat_level")
                    }
            return True
            
        if det['label'] not in self.layer_config["L2_restricted_labels"]:
            return False
        return True

    def _enforcement_check(self, det, multiplier=1.0):
        """Final decision layer based on threat weighting."""
        label = det['label']
        
        # Map any person name or "Unknown" to standard "person" weight
        if label in ['person', 'Unknown'] or 'person_info' in det:
            weight = self.layer_config["L3_threat_weights"].get("person", 1.0)
        else:
            weight = self.layer_config["L3_threat_weights"].get(label, 0.1)
        
        # If we identified a criminal, massively increase the weight
        person_info = det.get('person_info')
        if person_info and person_info['status'] == 'CRIMINAL':
            weight = 2.0 # Force high severity
            det['label'] = f"CRIMINAL: {person_info['name']}"
            label = det['label']

        # Combined score calculation (with optional night/adaptation multiplier)
        score = (det['confidence'] * weight) * multiplier
        
        if score >= self.layer_config["L3_alert_threshold"]:
            severity = "HIGH" if weight >= 0.8 else "MEDIUM"
            
            # Enrich event with person name and status
            event_name = "Unknown"
            event_status = "UNKNOWN"
            if person_info:
                event_name = person_info.get("name", "Unknown")
                event_status = person_info.get("status", "UNKNOWN")
            
            return {
                "event": f"{label} Detected" if not label.startswith("CRIMINAL") else label,
                "severity": severity,
                "details": f"Score: {score:.2f} | Confidence: {det['confidence']:.2f}",
                "layer": "L3_ENFORCED",
                "person_name": event_name,
                "person_status": event_status
            }
        
        self._log_potential_breach(det, "L3", "Insufficient Threat Score")
        return None

    def _log_potential_breach(self, det, layer, reason):
        """Internal audit of signals that almost made it through."""
        log_entry = {
            "timestamp": datetime.datetime.now().isoformat(),
            "layer": layer,
            "reason": reason,
            "object": det['label'],
            "confidence": det['confidence']
        }
        self.breach_history.append(log_entry)
        # Keep only last 100 entries
        if len(self.breach_history) > 100:
            self.breach_history.pop(0)

    def apply_feedback(self, feedback):
        """
        Adaptive Learning: System becomes stronger after a breach is confirmed.
        """
        if feedback == "BREACH_CONFIRMED":
            self.adaptation_active = True
            # TIGHTEN SECURITY: Lower confidence threshold, increase threat weights
            self.layer_config["L1_min_confidence"] -= 0.1 # Look closer at weak signals
            for label in self.layer_config["L3_threat_weights"]:
                self.layer_config["L3_threat_weights"][label] += 0.1
            
            print(f"MASE Engine: BREACH DETECTED. Adaptation enabled. L1 Threshold now: {self.layer_config['L1_min_confidence']}")

        elif feedback == "RESET":
            self.adaptation_active = False
            self.layer_config["L1_min_confidence"] = settings.CONFIDENCE_THRESHOLD
            self.layer_config["L3_threat_weights"] = {"person": 1.0, "cell phone": 0.5, "backpack": 0.4}
            print("MASE Engine: System reset to stable state.")

        elif feedback == "FALSE_POSITIVE":
            # RELAX SECURITY: Increase confidence threshold to reduce noise
            self.layer_config["L1_min_confidence"] += 0.05
            print(f"MASE Engine: False positive handled. L1 Threshold raised to: {self.layer_config['L1_min_confidence']}")
        
        self._save_state()

    def get_health_stats(self, ai_latency=0):
        """Returns the current state of the adaptive layers and system performance."""
        return {
            "l1_threshold": round(self.layer_config["L1_min_confidence"], 2),
            "l3_sensitivity": round(self.layer_config["L3_alert_threshold"], 2),
            "adaptation_mode": "ACTIVE" if self.adaptation_active else "STABLE",
            "breach_count": len(self.breach_history),
            "cpu_usage": psutil.cpu_percent(),
            "ram_usage": psutil.virtual_memory().percent,
            "ai_latency": ai_latency
        }