import { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Card, Checkbox, Popconfirm, Skeleton, Space, Table, Tag, Tooltip, Typography, message } from 'antd';
import { LockOutlined, SaveOutlined, UndoOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { accessApi } from '../../api/access';
import type { AccessSnapshot, PermissionInfo, PermissionKey, RoleAccess } from '../../types';

type Row = { kind: 'group'; key: string; group: string } | { kind: 'permission'; key: string; info: PermissionInfo };

const sameSet = (a: PermissionKey[], b: PermissionKey[]) => a.length === b.length && a.every((k) => b.includes(k));

/** Toggle a permission together with what it depends on: turning one on turns its
 *  prerequisite on, turning a prerequisite off turns what needs it off. */
function toggled(
  current: PermissionKey[],
  key: PermissionKey,
  on: boolean,
  implies: AccessSnapshot['implies'],
): PermissionKey[] {
  const next = new Set(current);
  if (on) {
    for (let k: PermissionKey | undefined = key; k; k = implies[k]) next.add(k);
  } else {
    next.delete(key);
    let changed = true;
    while (changed) {
      changed = false;
      for (const [perm, needs] of Object.entries(implies) as [PermissionKey, PermissionKey][]) {
        if (next.has(perm) && !next.has(needs)) {
          next.delete(perm);
          changed = true;
        }
      }
    }
  }
  return [...next];
}

export default function AccessControl() {
  const queryClient = useQueryClient();
  const { data, isLoading, isError } = useQuery({ queryKey: ['access'], queryFn: accessApi.get });
  // What the admin has ticked but not saved yet, per role.
  const [draft, setDraft] = useState<Record<string, PermissionKey[]>>({});

  useEffect(() => {
    if (data) setDraft(Object.fromEntries(data.roles.map((r) => [r.role, r.granted])));
  }, [data]);

  const saved = (snapshot: AccessSnapshot) => {
    queryClient.setQueryData(['access'], snapshot);
    // Everyone's own permissions may have changed; the app re-reads them soon after.
    queryClient.invalidateQueries({ queryKey: ['users'] });
  };
  const fail = (e: any) => message.error(e.response?.data?.detail || 'Could not save');

  const saveMut = useMutation({
    mutationFn: ({ role, permissions }: { role: string; permissions: PermissionKey[] }) =>
      accessApi.setRole(role, permissions),
    onSuccess: (snapshot, { role }) => {
      saved(snapshot);
      message.success(`${snapshot.roles.find((r) => r.role === role)?.label} permissions saved`);
    },
    onError: fail,
  });
  const resetMut = useMutation({
    mutationFn: (role: string) => accessApi.resetRole(role),
    onSuccess: (snapshot) => {
      saved(snapshot);
      message.success('Permissions reset to the defaults');
    },
    onError: fail,
  });

  const rows: Row[] = useMemo(() => {
    const out: Row[] = [];
    let group = '';
    for (const info of data?.permissions ?? []) {
      if (info.group !== group) {
        group = info.group;
        out.push({ kind: 'group', key: `group-${group}`, group });
      }
      out.push({ kind: 'permission', key: info.key, info });
    }
    return out;
  }, [data]);

  if (isLoading) return <Skeleton active />;
  if (isError || !data) return <Alert type="error" showIcon message="Could not load permissions" />;

  const roleColumn = (role: RoleAccess) => ({
    title: (
      <Space direction="vertical" size={2} style={{ width: '100%' }}>
        <Space size={6}>
          <b>{role.label}</b>
          {!role.editable && (
            <Tooltip title="Admins can always do everything, so nobody can lock themselves out.">
              <LockOutlined />
            </Tooltip>
          )}
        </Space>
        {role.editable && (
          <Space size={4} wrap>
            <Button
              size="small"
              type="primary"
              icon={<SaveOutlined />}
              disabled={sameSet(draft[role.role] ?? [], role.granted)}
              loading={saveMut.isPending && saveMut.variables?.role === role.role}
              onClick={() => saveMut.mutate({ role: role.role, permissions: draft[role.role] ?? [] })}
            >
              Save
            </Button>
            <Popconfirm
              title={`Reset ${role.label} to the defaults?`}
              onConfirm={() => resetMut.mutate(role.role)}
            >
              <Button size="small" icon={<UndoOutlined />} disabled={sameSet(role.granted, role.defaults)}>
                Defaults
              </Button>
            </Popconfirm>
          </Space>
        )}
      </Space>
    ),
    key: role.role,
    width: 150,
    align: 'center' as const,
    onCell: (row: Row) => (row.kind === 'group' ? { colSpan: 0 } : {}),
    render: (_: unknown, row: Row) => {
      if (row.kind === 'group') return null;
      const ticked = role.editable ? (draft[role.role] ?? []).includes(row.info.key) : true;
      const changed = role.editable && ticked !== role.granted.includes(row.info.key);
      return (
        <Space size={4}>
          <Checkbox
            checked={ticked}
            disabled={!role.editable}
            onChange={(e) =>
              setDraft((d) => ({
                ...d,
                [role.role]: toggled(d[role.role] ?? [], row.info.key, e.target.checked, data.implies),
              }))
            }
          />
          {changed && <Tag color="gold" style={{ margin: 0 }}>edited</Tag>}
        </Space>
      );
    },
  });

  return (
    <Card title="Access Control">
      <Space direction="vertical" size={12} style={{ width: '100%' }}>
        <Alert
          type="info"
          showIcon
          message="Choose what each role can see and do"
          description={
            <>
              Admins always have every permission. Settings and user management stay admin-only. Without
              {' '}<b>See every job card</b>, a user sees only the job cards waiting at the production stages you
              assign them under User Management. Changes apply to signed-in users within a minute.
            </>
          }
        />
        <Table<Row>
          dataSource={rows}
          rowKey="key"
          pagination={false}
          size="middle"
          scroll={{ x: 800 }}
          columns={[
            {
              title: 'Permission',
              key: 'permission',
              onCell: (row) => (row.kind === 'group' ? { colSpan: 1 + data.roles.length } : {}),
              render: (_: unknown, row: Row) =>
                row.kind === 'group' ? (
                  <Typography.Text strong style={{ textTransform: 'uppercase', fontSize: 12, letterSpacing: 0.5 }}>
                    {row.group}
                  </Typography.Text>
                ) : (
                  <div>
                    <div style={{ fontWeight: 500 }}>{row.info.label}</div>
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>{row.info.description}</Typography.Text>
                  </div>
                ),
            },
            ...data.roles.map(roleColumn),
          ]}
        />
      </Space>
    </Card>
  );
}
