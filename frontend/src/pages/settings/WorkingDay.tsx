import { useEffect, useState } from 'react';
import { Button, Card, Space, TimePicker, Typography, message } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs, { type Dayjs } from 'dayjs';
import api from '../../api/client';

const KEY = 'day_end_time';
const DEFAULT_TIME = '19:00';

const toDayjs = (hhmm: string) => {
  const [h, m] = hhmm.split(':').map(Number);
  return dayjs().hour(h).minute(m).second(0);
};

/** The shop's closing time: after it, everyone who worked on production that
 * day is asked for their day-end inputs. */
export default function WorkingDay() {
  const queryClient = useQueryClient();
  const { data: saved } = useQuery({
    queryKey: ['setting', KEY],
    queryFn: () =>
      api
        .get<{ value: { time?: string } }>(`/settings/${KEY}`)
        .then((r) => r.data.value?.time || DEFAULT_TIME)
        .catch((e) => (e.response?.status === 404 ? DEFAULT_TIME : Promise.reject(e))),
  });
  const [value, setValue] = useState<Dayjs | null>(null);
  useEffect(() => {
    if (saved) setValue(toDayjs(saved));
  }, [saved]);

  const save = useMutation({
    mutationFn: (time: string) => api.put(`/settings/${KEY}`, { value: { time } }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['setting', KEY] });
      message.success('Closing time saved');
    },
    onError: () => message.error('Could not save the closing time'),
  });

  return (
    <Card title="Working Day">
      <Typography.Paragraph type="secondary">
        When the day ends, everyone who worked on a production stage that day gets a notification asking for
        the material they used (ink, UV, film, gum, chemical, thinner) on each job card they worked on.
      </Typography.Paragraph>
      <Space wrap>
        <Typography.Text strong>Closing time</Typography.Text>
        <TimePicker
          value={value}
          onChange={setValue}
          format="h:mm A"
          use12Hours
          minuteStep={5}
          allowClear={false}
        />
        <Button
          type="primary"
          disabled={!value || value.format('HH:mm') === saved}
          loading={save.isPending}
          onClick={() => value && save.mutate(value.format('HH:mm'))}
        >
          Save
        </Button>
      </Space>
    </Card>
  );
}
