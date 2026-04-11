import { Bell, BellOff, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { usePushNotifications } from '@/hooks/usePushNotifications';

const NotificationSettings = () => {
  const { 
    isSupported, 
    isSubscribed, 
    permission, 
    loading, 
    subscribe, 
    unsubscribe 
  } = usePushNotifications();

  if (!isSupported) {
    return (
      <Card className="border-yellow-200 bg-yellow-50">
        <CardHeader className="pb-3">
          <CardTitle className="text-base flex items-center gap-2">
            <BellOff className="w-5 h-5 text-yellow-600" />
            Notifications Not Supported
          </CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-yellow-700">
            Push notifications are not supported in this browser. Try using Chrome, Firefox, or Edge on desktop or mobile.
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card data-testid="notification-settings-card">
      <CardHeader className="pb-3">
        <CardTitle className="text-base flex items-center gap-2">
          <Bell className="w-5 h-5 text-primary" />
          Deadline Reminders
        </CardTitle>
        <CardDescription>
          Get notified 30 minutes before task deadlines
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="flex items-center justify-between">
          <div className="space-y-1">
            <p className="text-sm font-medium">
              {isSubscribed ? 'Notifications Enabled' : 'Notifications Disabled'}
            </p>
            <p className="text-xs text-muted-foreground">
              {permission === 'denied' && 'Permission blocked in browser settings'}
              {permission !== 'denied' && isSubscribed && 'You will receive push notifications for upcoming deadlines'}
              {permission !== 'denied' && !isSubscribed && 'Enable to receive deadline reminders on your device'}
            </p>
          </div>

          {permission === 'denied' && (
            <Button variant="outline" disabled>
              <BellOff className="w-4 h-4 mr-2" />
              Blocked
            </Button>
          )}
          {permission !== 'denied' && isSubscribed && (
            <Button
              variant="outline"
              onClick={unsubscribe}
              disabled={loading}
              data-testid="disable-notifications-btn"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
              ) : (
                <BellOff className="w-4 h-4 mr-2" />
              )}
              Disable
            </Button>
          )}
          {permission !== 'denied' && !isSubscribed && (
            <Button
              onClick={subscribe}
              disabled={loading}
              className="btn-primary"
              data-testid="enable-notifications-btn"
            >
              {loading ? (
                <Loader2 className="w-4 h-4 mr-2 animate-spin" />
              ) : (
                <Bell className="w-4 h-4 mr-2" />
              )}
              Enable
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
};

export default NotificationSettings;
