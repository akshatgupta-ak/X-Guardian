import time

class AdaptiveSecurityLayer:
    def __init__(self):
        self.history = []
        self.sensitivity = 0.5
        self.false_positive_count = 0
        self.cooldowns = {} # key: object_label, value: expiry_time

    def analyze(self, detections):
        """
        Processes detections and returns only 'high-value' events.
        Implements a simple cooldown to prevent alert fatigue.
        """
        filtered_events = []
        current_time = time.time()

        for det in detections:
            label = det['label']
            
            # Check cooldown
            if label in self.cooldowns:
                if current_time < self.cooldowns[label]:
                    continue
            
            # Person detection is always high priority in this version
            if label == 'person':
                filtered_events.append({
                    "event": "Person Detected",
                    "severity": "HIGH",
                    "details": f"Confidence: {det['confidence']:.2f}"
                })
                # Add a 10-second cooldown for the same label to avoid spam
                self.cooldowns[label] = current_time + 10
            
            # Potential breach detection (e.g., specific objects)
            elif label in ['cell phone', 'backpack']:
                filtered_events.append({
                    "event": "Suspicious Object",
                    "severity": "MEDIUM",
                    "details": f"Detected: {label}"
                })
                self.cooldowns[label] = current_time + 30

        return filtered_events

    def update_rules(self, feedback):
        """
        Simulate learning: If user marks as 'false positive', decrease sensitivity.
        """
        if feedback == "FALSE_POSITIVE":
            self.sensitivity -= 0.05
            self.false_positive_count += 1
            print(f"Adaptive Layer: Learning... New Sensitivity: {self.sensitivity}")
