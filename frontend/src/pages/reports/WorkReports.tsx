import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Alert, Button, Card, Col, DatePicker, Descriptions, Drawer, Empty, Popover, Row, Segmented, Space, Statistic,
  Table, Tabs, Tag, Tooltip, Typography, message,
} from 'antd';
import { DownloadOutlined, LeftOutlined, ReloadOutlined, RightOutlined } from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import dayjs, { Dayjs } from 'dayjs';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from 'recharts';
import {
  reportsApi, type MaterialTotal, type PersonWork, type ReportPeriod, type StageWork, type WorkDetail, type WorkEntry,
} from '../../api/reports';
import { SECTION_LABELS } from '../../constants/productionSections';

const { Title, Text } = Typography;

const PERIODS: { label: string; value: ReportPeriod }[] = [
  { label: 'Day', value: 'day' },
  { label: 'Week', value: 'week' },
  { label: 'Month', value: 'month' },
  { label: 'Quarter', value: 'quarter' },
];

const ROLE_COLORS: Record<string, string> = { operator: 'blue', manager: 'purple', admin: 'gold', super_admin: 'red' };
const EVENT_COLORS: Record<string, string> = { started: 'blue', updated: 'default', completed: 'green', reopened: 'orange' };

const stage = (s: string) => SECTION_LABELS[s] ?? s;
const num = (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString('en-IN'));
const pct = (n: number | null | undefined) => (n == null ? '—' : `${n}%`);

function duration(seconds: number | null | undefined): string {
  if (!seconds) return '—';
  const h = Math.floor(seconds / 3600);
  const m = Math.round((seconds % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m`;
}

function materialText(m: MaterialTotal): string {
  const amount = m.entries > m.unreadable ? `${m.total}${m.unit ? ` ${m.unit}` : ''}` : 'not a number';
  return `${m.label}: ${amount}`;
}

function MaterialsCell({ materials }: { materials: MaterialTotal[] }) {
  if (!materials.length) return <Text type="secondary">—</Text>;
  const content = (
    <div style={{ maxWidth: 320 }}>
      {materials.map((m) => (
        <div key={`${m.stage}-${m.field}-${m.unit}`}>
          <Text type="secondary">{stage(m.stage)}</Text> {materialText(m)}
          {m.unreadable > 0 && <Text type="warning"> ({m.unreadable} entries without a number)</Text>}
        </div>
      ))}
    </div>
  );
  return (
    <Popover content={content} title="Materials used">
      <Tag style={{ cursor: 'pointer' }}>{materials.length} item{materials.length > 1 ? 's' : ''}</Tag>
    </Popover>
  );
}

function MaterialsTable({ materials }: { materials: MaterialTotal[] }) {
  return (
    <Table<MaterialTotal>
      size="small"
      rowKey={(m) => `${m.stage}-${m.field}-${m.unit}`}
      dataSource={materials}
      pagination={false}
      locale={{ emptyText: 'No material recorded on completed stages' }}
      columns={[
        { title: 'Stage', dataIndex: 'stage', render: stage },
        { title: 'Material', dataIndex: 'label' },
        { title: 'Total', dataIndex: 'total', align: 'right', render: (t: number, m) => `${t}${m.unit ? ` ${m.unit}` : ''}` },
        { title: 'Entries', dataIndex: 'entries', align: 'right' },
        {
          title: 'Unreadable',
          dataIndex: 'unreadable',
          align: 'right',
          render: (n: number) => (n ? <Tooltip title="Typed without a number, so not added to the total"><Text type="warning">{n}</Text></Tooltip> : 0),
        },
      ]}
    />
  );
}

function PersonDrawer({ person, period, on, onClose }: {
  person: PersonWork | null; period: ReportPeriod; on: string; onClose: () => void;
}) {
  const userId = person?.user_id ?? null;
  const { data, isLoading, isError } = useQuery({
    queryKey: ['work-report-person', userId, period, on],
    queryFn: () => reportsApi.person(userId as number, period, on),
    enabled: userId != null,
  });

  return (
    <Drawer
      open={person != null}
      onClose={onClose}
      width={Math.min(1000, window.innerWidth - 40)}
      title={person ? <Space>{person.name}<Tag color={ROLE_COLORS[person.role ?? '']}>{person.role}</Tag></Space> : null}
      extra={data && <Text type="secondary">{data.period.label}</Text>}
      destroyOnClose
    >
      {person?.user_id == null && <Alert type="info" message="This user has been removed; only the summary is available." />}
      {isError && <Alert type="error" message="Could not load the details." />}
      {isLoading && <Card loading />}
      {data && <PersonDetail data={data} />}
    </Drawer>
  );
}

function PersonDetail({ data }: { data: WorkDetail }) {
  const p = data.person;
  const multiDay = data.period.kind !== 'day';
  return (
    <>
      <Descriptions size="small" bordered column={{ xs: 1, sm: 2, md: 3 }} style={{ marginBottom: 16 }}>
        <Descriptions.Item label="Jobs worked">{p.jobs_worked}</Descriptions.Item>
        <Descriptions.Item label="Stages completed">{p.stages_completed}</Descriptions.Item>
        <Descriptions.Item label="Reworked">{p.reworked} {p.rework_pct != null && <Text type="secondary">({p.rework_pct}%)</Text>}</Descriptions.Item>
        <Descriptions.Item label="Sheets in">{num(p.sheets_in)}</Descriptions.Item>
        <Descriptions.Item label="Net output">{num(p.net_output)}</Descriptions.Item>
        <Descriptions.Item label="Wastage">{num(p.wastage)} <Text type="secondary">({pct(p.wastage_pct)})</Text></Descriptions.Item>
        <Descriptions.Item label="Avg. time per stage">{p.avg_stage_minutes != null ? `${p.avg_stage_minutes} min` : '—'}</Descriptions.Item>
        <Descriptions.Item label="Sheets per hour">{num(p.sheets_per_hour)}</Descriptions.Item>
        <Descriptions.Item label="Active days">{p.active_days}</Descriptions.Item>
        <Descriptions.Item label="Job card saves">{p.updates}</Descriptions.Item>
        <Descriptions.Item label="Office actions">{p.office_actions}</Descriptions.Item>
        <Descriptions.Item label="Stages assigned">
          {p.production_stages.length ? p.production_stages.map((s) => <Tag key={s}>{stage(s)}</Tag>) : '—'}
        </Descriptions.Item>
      </Descriptions>

      <Tabs
        items={[
          {
            key: 'stages',
            label: 'By stage',
            children: (
              <Table<StageWork>
                size="small"
                rowKey="stage"
                dataSource={data.by_stage}
                pagination={false}
                locale={{ emptyText: 'No production work in this period' }}
                columns={[
                  { title: 'Stage', dataIndex: 'stage', render: stage },
                  { title: 'Completed', dataIndex: 'completed', align: 'right' },
                  { title: 'Reworked', dataIndex: 'reworked', align: 'right' },
                  { title: 'Saves', dataIndex: 'updates', align: 'right' },
                  { title: 'Sheets in', dataIndex: 'sheets_in', align: 'right', render: num },
                  { title: 'Net output', dataIndex: 'net_output', align: 'right', render: num },
                  { title: 'Wastage', dataIndex: 'wastage', align: 'right', render: (w: number, r) => <>{num(w)} <Text type="secondary">({pct(r.wastage_pct)})</Text></> },
                  { title: 'Time', dataIndex: 'work_seconds', align: 'right', render: duration },
                  { title: 'Sheets/hr', dataIndex: 'sheets_per_hour', align: 'right', render: num },
                ]}
              />
            ),
          },
          { key: 'materials', label: 'Materials', children: <MaterialsTable materials={p.materials} /> },
          {
            key: 'jobs',
            label: `Jobs (${data.jobs.length})`,
            children: (
              <Table
                size="small"
                rowKey="order_id"
                dataSource={data.jobs}
                pagination={{ pageSize: 20, hideOnSinglePage: true }}
                columns={[
                  { title: 'Job #', dataIndex: 'job_number', render: (n: number | null, r) => <Link to={`/jobs/${r.order_id}`}>{n ?? r.order_id}</Link> },
                  { title: 'Job', dataIndex: 'job_name' },
                  { title: 'Customer', dataIndex: 'party_name' },
                  { title: 'Worked on', dataIndex: 'stages', render: (s: string[]) => s.map((x) => <Tag key={x}>{stage(x)}</Tag>) },
                  { title: 'Completed', dataIndex: 'completed_stages', render: (s: string[]) => s.map((x) => <Tag color="green" key={x}>{stage(x)}</Tag>) },
                  { title: 'Net output', dataIndex: 'net_output', align: 'right', render: num },
                  { title: 'Last', dataIndex: 'last_at', render: (d: string) => dayjs(d).format('DD MMM HH:mm') },
                ]}
              />
            ),
          },
          ...(multiDay ? [{
            key: 'days',
            label: 'Day by day',
            children: data.by_day.length ? (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={data.by_day.map((d) => ({ ...d, day: dayjs(d.day).format('DD MMM') }))}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="day" />
                  <YAxis allowDecimals={false} />
                  <ChartTooltip />
                  <Bar dataKey="stages_completed" name="Stages completed" fill="#52c41a" />
                  <Bar dataKey="updates" name="Saves" fill="#1677ff" />
                </BarChart>
              </ResponsiveContainer>
            ) : <Empty description="No work in this period" />,
          }] : []),
          {
            key: 'entries',
            label: 'Activity',
            children: (
              <>
                {data.entries.length >= data.entry_limit && (
                  <Alert type="info" showIcon style={{ marginBottom: 8 }} message={`Showing the latest ${data.entry_limit} entries. Pick a shorter period to see everything.`} />
                )}
                <Table<WorkEntry>
                  size="small"
                  rowKey="id"
                  dataSource={data.entries}
                  pagination={{ pageSize: 25, hideOnSinglePage: true }}
                  columns={[
                    { title: 'When', dataIndex: 'occurred_at', render: (d: string) => dayjs(d).format('DD MMM HH:mm') },
                    { title: 'Job #', dataIndex: 'job_number', render: (n: number | null, r) => <Link to={`/jobs/${r.order_id}`}>{n ?? r.order_id}</Link> },
                    { title: 'Stage', dataIndex: 'stage', render: stage },
                    {
                      title: 'What',
                      dataIndex: 'event',
                      render: (e: string, r) => (
                        <Space size={4}>
                          <Tag color={EVENT_COLORS[e]}>{e}</Tag>
                          {r.source === 'auto' && <Tooltip title="Done by the system after this person's save"><Tag>auto</Tag></Tooltip>}
                          {r.standing === false && <Tooltip title="The stage was reopened later"><Tag color="orange">redone</Tag></Tooltip>}
                        </Space>
                      ),
                    },
                    { title: 'Net', dataIndex: 'net_qty', align: 'right', render: num },
                    { title: 'Wastage', dataIndex: 'wastage', align: 'right', render: num },
                    {
                      title: 'Materials',
                      dataIndex: 'materials',
                      render: (m: WorkEntry['materials']) => Object.entries(m).map(([k, v]) => <Tag key={k}>{k}: {v.raw}</Tag>),
                    },
                    { title: 'Time', dataIndex: 'duration_seconds', align: 'right', render: duration },
                  ]}
                />
              </>
            ),
          },
          ...(data.office.length ? [{
            key: 'office',
            label: 'Office work',
            children: (
              <Table
                size="small"
                rowKey={(r) => `${r.table}-${r.action}`}
                dataSource={data.office}
                pagination={false}
                columns={[
                  { title: 'Record', dataIndex: 'table' },
                  { title: 'Action', dataIndex: 'action' },
                  { title: 'Count', dataIndex: 'count', align: 'right' },
                ]}
              />
            ),
          }] : []),
        ]}
      />
    </>
  );
}

export default function WorkReports() {
  const [period, setPeriod] = useState<ReportPeriod>('week');
  const [on, setOn] = useState<Dayjs>(dayjs());
  const [selected, setSelected] = useState<PersonWork | null>(null);
  const [exporting, setExporting] = useState(false);
  const onKey = on.format('YYYY-MM-DD');

  const { data, isFetching, isError, refetch } = useQuery({
    queryKey: ['work-report', period, onKey],
    queryFn: () => reportsApi.work(period, onKey),
    staleTime: 30_000,
  });

  const exportCsv = async () => {
    setExporting(true);
    try {
      const blob = await reportsApi.exportCsv(period, onKey);
      const url = URL.createObjectURL(new Blob([blob], { type: 'text/csv' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `work-report-${period}-${data?.period.start ?? onKey}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      message.error('Could not download the report');
    } finally {
      setExporting(false);
    }
  };

  const team = data?.team;
  const isFuture = data ? dayjs(data.period.next).isAfter(dayjs()) : false;

  return (
    <div>
      <Row justify="space-between" align="middle" gutter={[8, 8]} style={{ marginBottom: 16 }}>
        <Col>
          <Title level={4} style={{ margin: 0 }}>Work Reports</Title>
          <Text type="secondary">What each person worked on: stages, sheets, wastage and materials.</Text>
        </Col>
        <Col>
          <Space wrap>
            <Segmented options={PERIODS} value={period} onChange={(v) => setPeriod(v as ReportPeriod)} />
            <Button icon={<LeftOutlined />} onClick={() => data && setOn(dayjs(data.period.previous))} />
            <DatePicker
              value={on}
              onChange={(d) => d && setOn(d)}
              picker={period === 'month' || period === 'quarter' ? 'month' : 'date'}
              allowClear={false}
              disabledDate={(d) => d.isAfter(dayjs(), 'day')}
            />
            <Button icon={<RightOutlined />} disabled={isFuture} onClick={() => data && setOn(dayjs(data.period.next))} />
            <Button onClick={() => setOn(dayjs())}>Today</Button>
            <Button icon={<ReloadOutlined />} loading={isFetching} onClick={() => refetch()} />
            <Button icon={<DownloadOutlined />} loading={exporting} onClick={exportCsv}>CSV</Button>
          </Space>
        </Col>
      </Row>

      {isError && <Alert type="error" message="Could not load the report." style={{ marginBottom: 16 }} />}

      <Card size="small" style={{ marginBottom: 16 }} loading={!data && isFetching}>
        <Text strong>{data?.period.label}</Text>
        <Row gutter={16} style={{ marginTop: 8 }}>
          <Col xs={12} md={4}><Statistic title="People active" value={team?.people_active ?? 0} /></Col>
          <Col xs={12} md={4}><Statistic title="Jobs worked" value={team?.jobs_worked ?? 0} /></Col>
          <Col xs={12} md={4}><Statistic title="Stages completed" value={team?.stages_completed ?? 0} /></Col>
          <Col xs={12} md={4}><Statistic title="Net output" value={team?.net_output ?? 0} /></Col>
          <Col xs={12} md={4}><Statistic title="Wastage" value={team?.wastage_pct ?? '—'} suffix={team?.wastage_pct != null ? '%' : ''} /></Col>
          <Col xs={12} md={4}><Statistic title="Reworked stages" value={team?.reworked ?? 0} /></Col>
        </Row>
      </Card>

      <Table<PersonWork>
        rowKey={(r) => r.user_id ?? `removed-${r.name}`}
        loading={isFetching}
        dataSource={data?.people ?? []}
        pagination={false}
        scroll={{ x: 1200 }}
        onRow={(r) => ({ onClick: () => setSelected(r), style: { cursor: 'pointer' } })}
        columns={[
          {
            title: 'Person',
            dataIndex: 'name',
            fixed: 'left',
            render: (n: string, r) => (
              <Space direction="vertical" size={0}>
                <Text strong>{n}</Text>
                <Space size={4}>
                  <Tag color={ROLE_COLORS[r.role ?? '']}>{r.role ?? '—'}</Tag>
                  {!r.active && <Tag>inactive</Tag>}
                </Space>
              </Space>
            ),
          },
          { title: 'Jobs', dataIndex: 'jobs_worked', align: 'right', sorter: (a, b) => a.jobs_worked - b.jobs_worked },
          { title: 'Stages done', dataIndex: 'stages_completed', align: 'right', sorter: (a, b) => a.stages_completed - b.stages_completed },
          {
            title: <Tooltip title="Completed stages that were reopened later">Reworked</Tooltip>,
            dataIndex: 'reworked',
            align: 'right',
            render: (n: number, r) => (n ? <Text type="warning">{n} ({pct(r.rework_pct)})</Text> : 0),
          },
          { title: 'Net output', dataIndex: 'net_output', align: 'right', render: num, sorter: (a, b) => a.net_output - b.net_output },
          {
            title: 'Wastage',
            dataIndex: 'wastage',
            align: 'right',
            render: (w: number, r) => <>{num(w)} <Text type="secondary">({pct(r.wastage_pct)})</Text></>,
            sorter: (a, b) => (a.wastage_pct ?? -1) - (b.wastage_pct ?? -1),
          },
          { title: 'Avg. stage time', dataIndex: 'avg_stage_minutes', align: 'right', render: (m: number | null) => (m == null ? '—' : `${m} min`) },
          { title: 'Sheets/hr', dataIndex: 'sheets_per_hour', align: 'right', render: num },
          { title: 'Active days', dataIndex: 'active_days', align: 'right' },
          { title: 'Saves', dataIndex: 'updates', align: 'right' },
          { title: 'Office actions', dataIndex: 'office_actions', align: 'right' },
          { title: 'Materials', dataIndex: 'materials', render: (m: MaterialTotal[]) => <MaterialsCell materials={m} /> },
        ]}
      />
      <Text type="secondary" style={{ display: 'block', marginTop: 8, fontSize: 12 }}>
        Days run midnight to midnight ({data?.period.timezone ?? 'business time'}); quarters follow the financial year.
        Sheets and materials are taken from each stage when it was completed. Stage time is known only when the stage start was recorded.
      </Text>

      <PersonDrawer person={selected} period={period} on={onKey} onClose={() => setSelected(null)} />
    </div>
  );
}
