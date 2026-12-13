import { Button, Card, Empty, List, Segmented, Space, Tag, Typography } from 'antd';
import { CheckOutlined } from '@ant-design/icons';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { notificationsApi } from '../../api/notifications';
import type { Notification } from '../../types';

const TYPE_COLOR: Record<string, string> = { info: 'blue', success: 'green', warning: 'orange', error: 'red' };

export default function NotificationsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [show, setShow] = useState<'all' | 'unread'>('all');
  const { data: notifications = [], isLoading } = useQuery({
    queryKey: ['notifications'],
    queryFn: notificationsApi.list,
    refetchInterval: 30000,
  });
  const unread = notifications.filter((n) => !n.is_read).length;
  const visible = show === 'unread' ? notifications.filter((n) => !n.is_read) : notifications;

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['notifications'] });
    queryClient.invalidateQueries({ queryKey: ['notifications-unread'] });
  };
  const open = async (item: Notification) => {
    if (!item.is_read) {
      await notificationsApi.markRead(item.id);
      refresh();
    }
    if (item.link) navigate(item.link);
  };

  return (
    <Card
      title={<Typography.Title level={4} style={{ margin: 0 }}>Notifications</Typography.Title>}
      extra={
        <Space wrap>
          <Segmented
            value={show}
            onChange={(v) => setShow(v as 'all' | 'unread')}
            options={[{ label: 'All', value: 'all' }, { label: `Unread (${unread})`, value: 'unread' }]}
          />
          <Button
            icon={<CheckOutlined />}
            disabled={unread === 0}
            onClick={async () => {
              await notificationsApi.markAllRead();
              refresh();
            }}
          >
            Mark all read
          </Button>
        </Space>
      }
    >
      <List
        loading={isLoading}
        dataSource={visible}
        locale={{ emptyText: <Empty description={show === 'unread' ? 'Nothing unread' : 'No notifications yet'} /> }}
        renderItem={(item) => (
          <List.Item
            onClick={() => void open(item)}
            style={{
              cursor: item.link || !item.is_read ? 'pointer' : 'default',
              background: item.is_read ? 'transparent' : 'rgba(22, 119, 255, 0.06)',
              borderRadius: 6,
              padding: '10px 12px',
            }}
            actions={
              item.is_read
                ? []
                : [
                    <Button
                      key="read"
                      type="link"
                      size="small"
                      onClick={async (e) => {
                        e.stopPropagation();
                        await notificationsApi.markRead(item.id);
                        refresh();
                      }}
                    >
                      Mark read
                    </Button>,
                  ]
            }
          >
            <List.Item.Meta
              title={
                <Space size={6}>
                  <Tag color={TYPE_COLOR[item.type] || 'default'} style={{ margin: 0 }}>{item.type}</Tag>
                  <span style={{ fontWeight: item.is_read ? 400 : 600 }}>{item.title}</span>
                </Space>
              }
              description={
                <>
                  <div>{item.message}</div>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {dayjs(item.created_at).format('DD MMM YYYY, h:mm A')} · {dayjs(item.created_at).fromNow()}
                  </Typography.Text>
                </>
              }
            />
          </List.Item>
        )}
      />
    </Card>
  );
}
