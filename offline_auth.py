import json
import os
import hashlib
from datetime import datetime, timedelta

class OfflineAuth:
    """Simple offline authentication cache to avoid logging in every time"""
    
    def __init__(self, cache_file='auth_cache.json'):
        self.cache_file = cache_file
        self.cache = {}
        self.load_cache()
    
    def load_cache(self):
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, 'r') as f:
                    self.cache = json.load(f)
            except:
                self.cache = {}
    
    def save_cache(self):
        try:
            with open(self.cache_file, 'w') as f:
                json.dump(self.cache, f)
        except:
            pass
    
    def is_valid_offline(self, username, hwid, max_age_days=7):
        """Check if offline cache is still valid"""
        key = f"{username}_{hwid}"
        if key in self.cache:
            saved = self.cache[key]
            timestamp = datetime.fromisoformat(saved['timestamp'])
            if datetime.now() - timestamp < timedelta(days=max_age_days):
                return True
        return False
    
    def save_offline_auth(self, username, hwid):
        """Save offline authentication"""
        key = f"{username}_{hwid}"
        self.cache[key] = {
            'username': username,
            'hwid': hwid,
            'timestamp': datetime.now().isoformat()
        }
        self.save_cache()