import { useEffect, useRef, useCallback, useState } from 'react';
import axios from 'axios';
import { MapPin, Check, X, Loader2 } from 'lucide-react';
import { devLog } from '@/utils/logger';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const PING_INTERVAL_MS = 60_000; // check every 60 seconds

const LocationTracker = () => {
  const [lastPing, setLastPing] = useState(null);
  const [tracking, setTracking] = useState(false);
  const intervalRef = useRef(null);

  const sendPing = useCallback(async () => {
    if (!navigator.geolocation) return;

    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          setTracking(true);
          const res = await axios.post(`${API}/manager/location-ping`, {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
          });
          if (res.data.tracked) {
            setLastPing(res.data);
          }
        } catch (err) {
          console.error('Location tracking error:', err.message);
        } finally {
          setTracking(false);
        }
      },
      (geoErr) => { devLog('Geolocation unavailable:', geoErr.message); },
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 30000 }
    );
  }, []);

  useEffect(() => {
    // Ping immediately on mount
    sendPing();
    // Then check every minute
    intervalRef.current = setInterval(sendPing, PING_INTERVAL_MS);
    return () => clearInterval(intervalRef.current);
  }, [sendPing]);

  if (!lastPing) {
    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground px-3 py-2 bg-muted/50 rounded-lg" data-testid="location-tracker">
        <MapPin className="w-3 h-3" />
        {tracking ? (
          <><Loader2 className="w-3 h-3 animate-spin" /> Tracking location...</>
        ) : (
          <span>Location tracking active</span>
        )}
      </div>
    );
  }

  return (
    <div
      className={`flex items-center gap-2 text-xs px-3 py-2 rounded-lg ${
        lastPing.withinRadius ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'
      }`}
      data-testid="location-tracker"
    >
      {lastPing.withinRadius ? (
        <Check className="w-3 h-3" />
      ) : (
        <X className="w-3 h-3" />
      )}
      <span>
        {lastPing.withinRadius ? 'At store' : `${lastPing.distance}m from store`}
        {lastPing.slot && <span className="ml-1 opacity-70">({lastPing.slot} IST)</span>}
      </span>
    </div>
  );
};

export default LocationTracker;
