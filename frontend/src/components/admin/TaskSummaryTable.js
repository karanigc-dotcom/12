import { CheckCircle, XCircle, Clock, Smartphone, Calendar as CalendarIcon, Filter } from 'lucide-react';

/* ─── Cell renderers ─── */

const SingleCellTask = ({ task }) => {
  if (task.isGreen) {
    return (
      <div className="flex justify-center" title={task.hasDeadline ? 'Completed on time & approved' : 'Approved'}>
        <CheckCircle className="w-5 h-5 text-green-600" />
      </div>
    );
  }
  if (task.submitted) {
    return (
      <div className="flex justify-center" title={`Status: ${task.status}${task.hasDeadline && !task.onTime ? ' (Late)' : ''}`}>
        <XCircle className="w-5 h-5 text-red-400" />
      </div>
    );
  }
  return (
    <div className="flex justify-center" title="Not submitted">
      <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
    </div>
  );
};

const SingleCellAudit = ({ audit }) => {
  if (audit.isGreen) {
    return (
      <div className="flex justify-center" title="All 3 verified">
        <CheckCircle className="w-5 h-5 text-green-600" />
      </div>
    );
  }
  if (audit.hasAudit) {
    return (
      <div className="flex flex-col items-center" title={`${audit.verified}/3 verified`}>
        <XCircle className="w-5 h-5 text-red-400" />
        <span className="text-xs text-muted-foreground">{audit.verified}/3</span>
      </div>
    );
  }
  return (
    <div className="flex justify-center" title="No audit task">
      <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
    </div>
  );
};

const RangeCellTask = ({ task }) => {
  const { greenDays, totalDays, submittedDays } = task;
  const allGreen = greenDays === totalDays && totalDays > 0;
  const noneSubmitted = submittedDays === 0;

  if (allGreen) {
    return (
      <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days approved`}>
        <CheckCircle className="w-5 h-5 text-green-600" />
        <span className="text-xs text-green-600 font-medium">{greenDays}/{totalDays}</span>
      </div>
    );
  }
  if (noneSubmitted) {
    return (
      <div className="flex justify-center" title="Not submitted any day">
        <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days approved, ${submittedDays} submitted`}>
      <XCircle className="w-5 h-5 text-red-400" />
      <span className="text-xs text-muted-foreground font-medium">{greenDays}/{totalDays}</span>
    </div>
  );
};

const RangeCellAudit = ({ audit }) => {
  const { greenDays, totalDays, auditDays } = audit;
  const allGreen = greenDays === totalDays && totalDays > 0;

  if (allGreen) {
    return (
      <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days all verified`}>
        <CheckCircle className="w-5 h-5 text-green-600" />
        <span className="text-xs text-green-600 font-medium">{greenDays}/{totalDays}</span>
      </div>
    );
  }
  if (!auditDays || auditDays === 0) {
    return (
      <div className="flex justify-center" title="No audit tasks">
        <span className="w-5 h-5 rounded-full border-2 border-gray-300 inline-block"></span>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center" title={`${greenDays}/${totalDays} days fully verified`}>
      <XCircle className="w-5 h-5 text-red-400" />
      <span className="text-xs text-muted-foreground font-medium">{greenDays}/{totalDays}</span>
    </div>
  );
};

/* ─── Main Table Component ─── */

export const TaskSummaryTableInline = ({ yesterdaySummary, filteredStores, isRange, loadingSummary, summaryError, dateMode, onRetry }) => {
  if (loadingSummary) {
    return <div className="text-center py-8 text-muted-foreground">Loading summary...</div>;
  }
  if (summaryError) {
    return (
      <div className="text-center py-8 space-y-3">
        <p className="text-red-600 font-medium">Failed to load summary</p>
        <p className="text-sm text-muted-foreground">{summaryError}</p>
        <button onClick={onRetry} className="text-sm text-primary underline">Retry</button>
      </div>
    );
  }
  if (!yesterdaySummary || yesterdaySummary.stores?.length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        <CalendarIcon className="w-12 h-12 mx-auto mb-3 opacity-50" />
        <p>No data available for the selected {dateMode === 'range' ? 'date range' : 'date'}</p>
      </div>
    );
  }
  if (filteredStores.length === 0) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        <Filter className="w-12 h-12 mx-auto mb-3 opacity-50" />
        <p>No stores found for the selected retail head</p>
        <p className="text-sm mt-2">Try selecting a different retail head or "All Retail Heads"</p>
      </div>
    );
  }

  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="summary-table">
          <thead>
            <tr className="border-b bg-muted/50">
              <th className="text-left py-3 px-4 font-semibold sticky left-0 bg-muted/50 z-10">Store</th>
              {yesterdaySummary.tasks?.map((task) => (
                <th key={task.id} className="text-center py-3 px-3 font-semibold min-w-[100px]">
                  <div className="flex flex-col items-center gap-1">
                    <span className="text-xs leading-tight">{task.title}</span>
                    {task.hasDeadline && <Clock className="w-3 h-3 text-yellow-600" title="Time-bound task" />}
                  </div>
                </th>
              ))}
              <th className="text-center py-3 px-3 font-semibold min-w-[100px] bg-blue-50">
                <div className="flex flex-col items-center gap-1">
                  <span className="text-xs leading-tight">Mobile Audit</span>
                  <Smartphone className="w-3 h-3 text-blue-600" />
                </div>
              </th>
            </tr>
          </thead>
          <tbody>
            {filteredStores.map((store) => (
              <tr key={store.storeId} className="border-b hover:bg-muted/30">
                <td className="py-3 px-4 sticky left-0 bg-white z-10">
                  <div className="font-medium">{store.storeName}</div>
                  <div className="text-xs text-muted-foreground">{store.storeId}</div>
                </td>
                {store.tasks?.map((task) => (
                  <td key={task.taskId} className="text-center py-3 px-3">
                    {isRange ? <RangeCellTask task={task} /> : <SingleCellTask task={task} />}
                  </td>
                ))}
                <td className="text-center py-3 px-3 bg-blue-50/50">
                  {isRange ? <RangeCellAudit audit={store.mobileAudit} /> : <SingleCellAudit audit={store.mobileAudit} />}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {yesterdaySummary?.stores?.length > 0 && (
        <div className="mt-4 pt-4 border-t flex flex-wrap gap-6 text-xs text-muted-foreground">
          <div className="flex items-center gap-2">
            <CheckCircle className="w-4 h-4 text-green-600" />
            <span>{isRange ? 'All days completed & approved' : 'Completed & Approved'}</span>
          </div>
          <div className="flex items-center gap-2">
            <XCircle className="w-4 h-4 text-red-400" />
            <span>{isRange ? 'Partially completed / not approved' : 'Submitted but not approved/on-time'}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-4 h-4 rounded-full border-2 border-gray-300 inline-block"></span>
            <span>Not submitted</span>
          </div>
          <div className="flex items-center gap-2">
            <Clock className="w-3 h-3 text-yellow-600" />
            <span>Time-bound task (must be on-time)</span>
          </div>
          {isRange && (
            <div className="flex items-center gap-2">
              <span className="text-xs font-mono bg-muted px-1 rounded">X/Y</span>
              <span>Green days out of total days</span>
            </div>
          )}
        </div>
      )}
    </>
  );
};
