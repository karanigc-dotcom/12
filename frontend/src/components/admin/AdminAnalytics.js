import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Users, Store, ClipboardList, FileCheck } from 'lucide-react';

const AdminAnalytics = ({ stats }) => {
  if (!stats) {
    return <div>Loading analytics...</div>;
  }

  const cards = [
    {
      title: 'Total Users',
      value: stats.totalUsers,
      icon: Users,
      color: 'text-blue-600',
      testId: 'analytics-users',
    },
    {
      title: 'Total Stores',
      value: stats.totalStores,
      icon: Store,
      color: 'text-green-600',
      testId: 'analytics-stores',
    },
    {
      title: 'Task Templates',
      value: stats.totalTasks,
      icon: ClipboardList,
      color: 'text-yellow-600',
      testId: 'analytics-tasks',
    },
    {
      title: 'Total Submissions',
      value: stats.totalSubmissions,
      icon: FileCheck,
      color: 'text-purple-600',
      testId: 'analytics-submissions',
    },
  ];

  return (
    <div>
      <h2 className="text-2xl font-semibold mb-6">System Overview</h2>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <Card key={card.title} className="card-hover" data-testid={card.testId}>
              <CardHeader className="pb-3">
                <CardDescription className="text-xs uppercase tracking-wider flex items-center">
                  <Icon className={`w-4 h-4 mr-2 ${card.color}`} />
                  {card.title}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className={`text-4xl font-bold ${card.color}`}>{card.value}</div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
};

export default AdminAnalytics;
