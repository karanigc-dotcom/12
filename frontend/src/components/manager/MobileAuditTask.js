import { useState, useEffect } from 'react';
import axios from 'axios';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { toast } from 'sonner';
import { Smartphone, Camera, CheckCircle, AlertCircle } from 'lucide-react';
import { compressImage } from '@/utils/imageCompression';
import AuditPhotoDialog from './AuditPhotoDialog';
import { devLog } from '@/utils/logger';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const VERIFICATION_STYLES = {
  verified: 'bg-green-50 border-green-200',
  failed: 'bg-red-50 border-red-200',
  review_needed: 'bg-yellow-50 border-yellow-200',
};
const STATUS_LABELS = {
  verified: { text: 'Verified', color: 'text-green-600', Icon: CheckCircle },
  failed: { text: 'Not Found', color: 'text-red-600', Icon: AlertCircle },
  review_needed: { text: 'Under Review', color: 'text-yellow-600', Icon: AlertCircle },
};

const MobileAuditTask = () => {
  const [auditData, setAuditData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedMobile, setSelectedMobile] = useState(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadedImage, setUploadedImage] = useState(null);

  useEffect(() => { fetchAuditTask(); }, []);

  const fetchAuditTask = async () => {
    try { setLoading(true); const res = await axios.get(`${API}/manager/mobile-audit`); setAuditData(res.data); }
    catch (err) { devLog('Failed to fetch mobile audit task:', err.message); }
    finally { setLoading(false); }
  };

  const handleImageUpload = async (e) => {
    const file = e.target.files[0];
    if (!file || !file.type.startsWith('image/')) { toast.error('Please select an image file'); return; }
    setUploading(true);
    try {
      toast.info('Compressing image...');
      const compressed = await compressImage(file, { maxWidth: 1600, maxHeight: 1600, quality: 0.8 });
      setUploadedImage(compressed);
      toast.success('Image ready for submission');
    } catch { toast.error('Failed to process image'); }
    finally { setUploading(false); }
  };

  const handleSubmitAudit = async () => {
    if (!uploadedImage || !selectedMobile) { toast.error('Please upload an image first'); return; }
    try {
      toast.info('Getting your location and verifying image...');
      const position = await new Promise((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, () => reject(new Error('Location access denied')), { enableHighAccuracy: true, timeout: 10000 })
      );
      const res = await axios.post(`${API}/manager/submit-mobile-audit`, {
        mobileId: selectedMobile.id, imageUrl: uploadedImage,
        latitude: position.coords.latitude, longitude: position.coords.longitude,
      });
      const v = res.data.verification;
      if (v?.status === 'verified') toast.success(`Verified! (${Math.round(v.confidence * 100)}% confidence)`);
      else if (v?.status === 'review_needed') toast.warning('Submitted for review');
      else if (v?.status === 'failed') toast.error('Serial not found - submitted for review');
      else toast.info(res.data.message);
      setDialogOpen(false); setSelectedMobile(null); setUploadedImage(null); fetchAuditTask();
    } catch (err) { toast.error(err.response?.data?.detail || err.message || 'Failed to submit'); }
  };

  const getSubmission = (mobileId) => auditData?.auditTask?.submittedImages?.find(s => s.mobileId === mobileId) || null;

  if (loading) return <Card><CardContent className="py-8 text-center text-muted-foreground">Loading audit task...</CardContent></Card>;
  if (!auditData?.hasAuditTask) return (
    <Card className="border-dashed"><CardHeader className="text-center">
      <Smartphone className="w-12 h-12 mx-auto text-muted-foreground mb-2" />
      <CardTitle className="text-lg">No Mobile Audit Today</CardTitle>
      <CardDescription>Mobile inventory audit has not been assigned yet.</CardDescription>
    </CardHeader></Card>
  );

  const task = auditData.auditTask;
  const submittedCount = task.submittedImages?.length || 0;
  const isComplete = task.status === 'completed';
  const allVerified = task.assignedMobiles.every(m => getSubmission(m.id)?.verification?.status === 'verified');

  if (isComplete && allVerified) return (
    <Card className="border-green-200 bg-green-50/50" data-testid="mobile-audit-complete-card">
      <CardContent className="py-4"><div className="flex items-center gap-3">
        <CheckCircle className="w-6 h-6 text-green-600 flex-shrink-0" />
        <div><p className="font-medium text-green-800">Daily Mobile Audit Complete</p>
          <p className="text-xs text-green-600">{submittedCount} mobiles verified successfully</p></div>
      </div></CardContent>
    </Card>
  );

  const pendingMobiles = task.assignedMobiles.filter(m => { const s = getSubmission(m.id); return !s || s.verification?.status !== 'verified'; });
  const verifiedCount = task.assignedMobiles.length - pendingMobiles.length;

  return (
    <>
      <Card data-testid="mobile-audit-card" className={isComplete ? 'border-green-200 bg-green-50' : ''}>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Smartphone className="w-5 h-5 text-primary" />
              <CardTitle className="text-lg">Daily Mobile Audit</CardTitle>
            </div>
            <span className="text-sm text-muted-foreground">
              {submittedCount}/{task.assignedMobiles.length} submitted
              {verifiedCount > 0 && <span className="text-green-600 ml-1">({verifiedCount} verified)</span>}
            </span>
          </div>
          <CardDescription>Take a photo of each mobile showing its serial number</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-3">
            {pendingMobiles.map((mobile, idx) => {
              const submission = getSubmission(mobile.id);
              const vStatus = submission?.verification?.status;
              const label = STATUS_LABELS[vStatus];
              return (
                <div key={mobile.id} className={`flex items-center justify-between p-4 rounded-lg border ${VERIFICATION_STYLES[vStatus] || (submission ? 'bg-blue-50 border-blue-200' : 'bg-secondary')}`}>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-xs font-semibold px-2 py-0.5 rounded bg-primary/10 text-primary">#{idx + 1}</span>
                      <span className="font-semibold">{mobile.modelName}</span>
                    </div>
                    <div className="mt-2 p-2 bg-white rounded border">
                      <div className="text-xs text-muted-foreground mb-1">Serial Number:</div>
                      <div className="font-mono text-sm font-bold tracking-wider break-all select-all">{mobile.serialNumber}</div>
                    </div>
                  </div>
                  {submission ? (
                    <div className="flex flex-col items-end gap-1 flex-shrink-0">
                      <div className="flex items-center gap-2">
                        {label ? <label.Icon className={`w-5 h-5 ${label.color}`} /> : <CheckCircle className="w-5 h-5 text-blue-600" />}
                        <span className={`text-sm font-medium ${label?.color || 'text-blue-600'}`}>{label?.text || 'Submitted'}</span>
                      </div>
                      {submission.verification && (
                        <span className="text-xs text-muted-foreground">
                          {submission.verification.manuallyApproved ? 'Approved manually' : submission.verification.confidence > 0 ? `${Math.round(submission.verification.confidence * 100)}% confidence` : ''}
                        </span>
                      )}
                    </div>
                  ) : (
                    <Button size="sm" onClick={() => { setSelectedMobile(mobile); setUploadedImage(null); setDialogOpen(true); }}
                      data-testid={`audit-mobile-${idx}`}>
                      <Camera className="w-4 h-4 mr-2" />Submit Photo
                    </Button>
                  )}
                </div>
              );
            })}
          </div>
          {!isComplete && (
            <div className="mt-4 p-3 bg-yellow-50 rounded-lg flex items-start gap-2 text-sm text-yellow-700">
              <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
              <span>Make sure the serial number is clearly visible in each photo</span>
            </div>
          )}
        </CardContent>
      </Card>

      <AuditPhotoDialog open={dialogOpen} onClose={() => setDialogOpen(false)} mobile={selectedMobile}
        uploadedImage={uploadedImage} setUploadedImage={setUploadedImage} uploading={uploading}
        onImageUpload={handleImageUpload} onSubmit={handleSubmitAudit} />
    </>
  );
};

export default MobileAuditTask;
