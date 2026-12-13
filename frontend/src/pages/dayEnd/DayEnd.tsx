import { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Card, Col, DatePicker, Empty, InputNumber, Row, Space, Spin, Tag, Typography, message } from 'antd';
import { CheckCircleOutlined } from '@ant-design/icons';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { dayEndApi } from '../../api/dayEnd';
import type { DayEndRow, DayEndSheet } from '../../types';

type Values = Record<string, Record<string, number | null>>;

const rowKey = (r: Pick<DayEndRow, 'order_id' | 'stage'>) => `${r.order_id}:${r.stage}`;

const valuesOf = (sheet: DayEndSheet): Values =>
  Object.fromEntries(
    sheet.rows.map((r) => [rowKey(r), Object.fromEntries(r.materials.map((m) => [m.field, m.value]))]),
  );

const clock = (hhmm: string) => {
  const [h, m] = hhmm.split(':').map(Number);
  return dayjs().hour(h).minute(m).format('h:mm A');
};

const EVENT_LABEL: Record<string, string> = {
  started: 'Started',
  updated: 'Worked on',
  completed: 'Completed',
  reopened: 'Reopened',
};

export default function DayEnd() {
  const [params, setParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { data: pending, isLoading: pendingLoading } = useQuery({
    queryKey: ['day-end-pending'],
    queryFn: dayEndApi.pending,
  });
  // Without a chosen date, open the oldest day still owed, else today.
  const date = params.get('date') || pending?.days[0]?.date || dayjs().format('YYYY-MM-DD');
  const { data: sheet, isLoading } = useQuery({
    queryKey: ['day-end', date],
    queryFn: () => dayEndApi.get(date),
    enabled: !!params.get('date') || !pendingLoading,
  });
  const [values, setValues] = useState<Values>({});
  useEffect(() => {
    if (sheet) setValues(valuesOf(sheet));
  }, [sheet]);

  const toFill = useMemo(() => (sheet?.rows ?? []).filter((r) => r.materials.length > 0), [sheet]);

  const submit = useMutation({
    mutationFn: () =>
      dayEndApi.submit(
        date,
        toFill.map((r) => ({ order_id: r.order_id, stage: r.stage, materials: values[rowKey(r)] ?? {} })),
      ),
    onSuccess: (data) => {
      queryClient.setQueryData(['day-end', date], data);
      queryClient.invalidateQueries({ queryKey: ['notifications'] });
      queryClient.invalidateQueries({ queryKey: ['notifications-unread'] });
      queryClient.invalidateQueries({ queryKey: ['day-end-pending'] });
      message.success('Day handed in');
    },
    onError: (e: { response?: { data?: { detail?: unknown } } }) => {
      const detail = e.response?.data?.detail;
      message.error(typeof detail === 'string' ? detail : 'Could not save your day-end inputs');
    },
  });

  const setAmount = (key: string, field: string, value: number | null) =>
    setValues((prev) => ({ ...prev, [key]: { ...(prev[key] ?? {}), [field]: value } }));

  const day = dayjs(date);
  return (
    <Card
      title={<Typography.Title level={4} style={{ margin: 0 }}>Day-End Inputs</Typography.Title>}
      extra={
        <DatePicker
          value={day}
          allowClear={false}
          format="DD MMM YYYY"
          disabledDate={(d) => d.isAfter(dayjs(), 'day')}
          onChange={(d) => d && setParams({ date: d.format('YYYY-MM-DD') })}
        />
      }
    >
      {isLoading || !sheet ? (
        <Spin />
      ) : (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Alert
            type={sheet.submitted_at ? 'success' : 'info'}
            showIcon
            icon={sheet.submitted_at ? <CheckCircleOutlined /> : undefined}
            message={
              sheet.submitted_at
                ? `Handed in at ${dayjs(sheet.submitted_at).format('DD MMM, h:mm A')}. You can still correct it.`
                : `Enter the material you used on each job card you worked on ${sheet.is_today ? 'today' : `on ${day.format('DD MMM YYYY')}`}. The day ends at ${clock(sheet.closing_time)}.`
            }
          />
          {sheet.rows.length === 0 ? (
            <Empty description="You did not work on a stage that takes material inputs on this day." />
          ) : (
            <Row gutter={[16, 16]}>
              {sheet.rows.map((r) => {
                const key = rowKey(r);
                return (
                  <Col xs={24} lg={12} key={key}>
                    <Card
                      size="small"
                      title={
                        <Space wrap size={6}>
                          <Link to={`/jobs/${r.order_id}/view`}>{r.job_number || r.order_number || `#${r.order_id}`}</Link>
                          <Tag color="geekblue">{r.stage_label}</Tag>
                        </Space>
                      }
                      extra={r.events.map((e) => (
                        <Tag key={e} color={e === 'completed' ? 'green' : undefined}>{EVENT_LABEL[e] ?? e}</Tag>
                      ))}
                    >
                      <Typography.Paragraph type="secondary" style={{ marginBottom: 12 }}>
                        {[r.job_name, r.party_name].filter(Boolean).join(' · ') || '—'}
                      </Typography.Paragraph>
                      {r.materials.length === 0 ? (
                        <Typography.Text type="secondary">Nothing to enter for this stage.</Typography.Text>
                      ) : (
                        <Row gutter={[12, 8]}>
                          {r.materials.map((m) => (
                            <Col xs={12} sm={8} key={m.field}>
                              <Typography.Text style={{ fontSize: 12 }}>{m.label}</Typography.Text>
                              <InputNumber
                                min={0}
                                max={1000000}
                                step={0.1}
                                precision={3}
                                style={{ width: '100%' }}
                                addonAfter={m.unit ?? undefined}
                                placeholder="0"
                                value={values[key]?.[m.field] ?? null}
                                onChange={(v) => setAmount(key, m.field, v == null ? null : Number(v))}
                              />
                              {m.job_total && m.job_total !== '0' && (
                                <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                                  Job total {m.job_total}
                                </Typography.Text>
                              )}
                            </Col>
                          ))}
                        </Row>
                      )}
                    </Card>
                  </Col>
                );
              })}
            </Row>
          )}
          {sheet.rows.length > 0 && (
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <Button type="primary" size="large" loading={submit.isPending} onClick={() => submit.mutate()}>
                {sheet.submitted_at ? 'Update day-end inputs' : 'Hand in my day'}
              </Button>
            </div>
          )}
        </Space>
      )}
    </Card>
  );
}
