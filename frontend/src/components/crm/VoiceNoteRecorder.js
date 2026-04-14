import { useState, useRef, useCallback } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { Mic, Square, Loader2, CheckCircle, AlertCircle } from 'lucide-react';
import { toast } from 'sonner';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const VoiceNoteRecorder = ({ leadId, onComplete }) => {
  const [state, setState] = useState('idle'); // idle | recording | processing | done | error
  const [elapsed, setElapsed] = useState(0);
  const [result, setResult] = useState(null);
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);
  const streamRef = useRef(null);

  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : 'audio/webm';
      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;
      chunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };

      recorder.start(1000);
      setState('recording');
      setElapsed(0);

      timerRef.current = setInterval(() => {
        setElapsed((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      devLog('Microphone access denied:', err.message);
      toast.error('Microphone access denied. Please allow microphone permissions.');
      setState('error');
    }
  }, []);

  const stopAndSubmit = useCallback(async () => {
    if (!mediaRecorderRef.current) return;

    clearInterval(timerRef.current);
    setState('processing');

    const recorder = mediaRecorderRef.current;

    const audioBlob = await new Promise((resolve) => {
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType });
        resolve(blob);
      };
      recorder.stop();
    });

    // Stop all tracks
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
    }

    if (audioBlob.size < 1000) {
      toast.error('Recording too short. Please try again.');
      setState('idle');
      return;
    }

    try {
      const response = await axios.post(
        `${API}/leads/voice-note-upload/${leadId}`,
        audioBlob,
        {
          headers: { 'Content-Type': 'application/octet-stream' },
          timeout: 60000,
        }
      );

      setResult(response.data);
      setState('done');
      toast.success('Voice note transcribed successfully!');

      if (onComplete) {
        onComplete(response.data);
      }
    } catch (err) {
      devLog('Voice note upload failed:', err.message);
      const detail = err.response?.data?.detail || 'Failed to process voice note';
      toast.error(detail);
      setState('error');
    }
  }, [leadId, onComplete]);

  const reset = () => {
    setState('idle');
    setElapsed(0);
    setResult(null);
    chunksRef.current = [];
  };

  const formatTime = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

  const sentimentColor = {
    positive: 'text-green-600 bg-green-50',
    neutral: 'text-blue-600 bg-blue-50',
    negative: 'text-red-600 bg-red-50',
  };

  return (
    <div className="space-y-3" data-testid="voice-note-recorder">
      {state === 'idle' && (
        <Button onClick={startRecording} variant="outline" className="w-full gap-2" data-testid="voice-start-btn">
          <Mic className="w-4 h-4 text-red-500" />
          Record Call Summary
        </Button>
      )}

      {state === 'recording' && (
        <Card className="border-red-200 bg-red-50/50">
          <CardContent className="p-3 flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="w-3 h-3 bg-red-500 rounded-full animate-pulse" />
              <span className="text-sm font-medium text-red-700">Recording... {formatTime(elapsed)}</span>
            </div>
            <Button size="sm" variant="destructive" onClick={stopAndSubmit} className="gap-1" data-testid="voice-stop-btn">
              <Square className="w-3 h-3" /> Stop & Transcribe
            </Button>
          </CardContent>
        </Card>
      )}

      {state === 'processing' && (
        <Card className="border-blue-200 bg-blue-50/50">
          <CardContent className="p-3 flex items-center gap-3">
            <Loader2 className="w-4 h-4 text-blue-600 animate-spin" />
            <span className="text-sm text-blue-700">Transcribing & analyzing... this may take a few seconds</span>
          </CardContent>
        </Card>
      )}

      {state === 'done' && result && (
        <Card className="border-green-200" data-testid="voice-note-result">
          <CardContent className="p-3 space-y-2">
            <div className="flex items-center gap-2 text-green-700 text-sm font-medium">
              <CheckCircle className="w-4 h-4" /> Voice Note Saved
            </div>
            <p className="text-xs text-muted-foreground">{result.transcript}</p>
            {result.aiInsights && (
              <div className="space-y-1.5 pt-1 border-t">
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-semibold uppercase text-muted-foreground">AI Summary</span>
                  {result.aiInsights.sentiment && (
                    <span className={`text-[10px] px-1.5 py-0.5 rounded-full font-medium ${sentimentColor[result.aiInsights.sentiment] || 'text-gray-600 bg-gray-50'}`}>
                      {result.aiInsights.sentiment}
                    </span>
                  )}
                </div>
                <p className="text-xs">{result.aiInsights.summary}</p>
                {result.aiInsights.keyInsight && (
                  <p className="text-xs text-muted-foreground italic">Key: {result.aiInsights.keyInsight}</p>
                )}
                {result.aiInsights.actionItems?.length > 0 && (
                  <div className="text-xs">
                    <span className="font-medium">Actions: </span>
                    {result.aiInsights.actionItems.join(' | ')}
                  </div>
                )}
                {result.statusUpdated && (
                  <p className="text-xs text-blue-600 font-medium">Status auto-updated to: {result.statusUpdated}</p>
                )}
              </div>
            )}
            <Button size="sm" variant="ghost" onClick={reset} className="text-xs" data-testid="voice-record-another">
              Record Another
            </Button>
          </CardContent>
        </Card>
      )}

      {state === 'error' && (
        <Card className="border-red-200 bg-red-50/50">
          <CardContent className="p-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-red-700 text-sm">
              <AlertCircle className="w-4 h-4" /> Failed — try again
            </div>
            <Button size="sm" variant="outline" onClick={reset} data-testid="voice-retry-btn">Retry</Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
};

export default VoiceNoteRecorder;
