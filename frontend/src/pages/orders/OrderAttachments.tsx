import { useEffect, useState } from 'react';
import {
  Card,
  Upload,
  Button,
  List,
  Tag,
  message,
  Popconfirm,
  Tooltip,
  Empty,
  Typography,
  Space,
  Modal,
  Spin,
  Grid,
} from 'antd';
import {
  UploadOutlined,
  FilePdfOutlined,
  FileImageOutlined,
  DeleteOutlined,
  DownloadOutlined,
  SwapOutlined,
  PaperClipOutlined,
  EyeOutlined,
} from '@ant-design/icons';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { attachmentsApi, type OrderAttachment } from '../../api/attachments';
import { useAuth } from '../../context/AuthContext';

interface Props {
  orderId: number;
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

const { useBreakpoint } = Grid;

export default function OrderAttachments({ orderId }: Props) {
  const { can } = useAuth();
  const canUpload = can('orders.manage');
  const isAdmin = can('orders.manage') && can('records.cancel');
  const queryClient = useQueryClient();
  const [uploading, setUploading] = useState(false);
  const [preview, setPreview] = useState<{ att: OrderAttachment; url: string } | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const screens = useBreakpoint();
  const isMobile = !screens.md;

  // Cleanup blob URL when preview closes / changes
  useEffect(() => {
    return () => {
      if (preview?.url) window.URL.revokeObjectURL(preview.url);
    };
  }, [preview]);

  const { data: attachments = [], isLoading } = useQuery({
    queryKey: ['order-attachments', orderId],
    queryFn: () => attachmentsApi.list(orderId),
    enabled: !!orderId,
  });

  const uploadMut = useMutation({
    mutationFn: (file: File) => attachmentsApi.upload(orderId, file),
    onSuccess: () => {
      message.success('File uploaded');
      queryClient.invalidateQueries({ queryKey: ['order-attachments', orderId] });
    },
    onError: (e: any) =>
      message.error(e.response?.data?.detail || 'Failed to upload'),
    onSettled: () => setUploading(false),
  });

  const replaceMut = useMutation({
    mutationFn: ({ id, file }: { id: number; file: File }) =>
      attachmentsApi.replace(orderId, id, file),
    onSuccess: () => {
      message.success('Attachment replaced');
      queryClient.invalidateQueries({ queryKey: ['order-attachments', orderId] });
    },
    onError: (e: any) =>
      message.error(e.response?.data?.detail || 'Failed to replace'),
  });

  const deleteMut = useMutation({
    mutationFn: (id: number) => attachmentsApi.remove(orderId, id),
    onSuccess: () => {
      message.success('Attachment removed');
      queryClient.invalidateQueries({ queryKey: ['order-attachments', orderId] });
    },
    onError: (e: any) =>
      message.error(e.response?.data?.detail || 'Failed to delete'),
  });

  const beforeUpload = (file: File) => {
    const okType = [
      'application/pdf',
      'image/jpeg',
      'image/png',
      'image/webp',
      'image/gif',
    ].includes(file.type);
    if (!okType) {
      message.error('Only PDF and image files are allowed');
      return Upload.LIST_IGNORE;
    }
    if (file.size > 10 * 1024 * 1024) {
      message.error('File must be smaller than 10 MB');
      return Upload.LIST_IGNORE;
    }
    setUploading(true);
    uploadMut.mutate(file);
    return false; // prevent auto upload
  };

  const handleReplace = (att: OrderAttachment) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'application/pdf,image/*';
    input.onchange = (e: any) => {
      const file = e.target?.files?.[0];
      if (file) replaceMut.mutate({ id: att.id, file });
    };
    input.click();
  };

  const handleDownload = async (att: OrderAttachment) => {
    try {
      const token = localStorage.getItem('access_token');
      const res = await fetch(attachmentsApi.downloadUrl(orderId, att.id), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error('Download failed');
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = att.original_filename;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      message.error('Failed to download');
    }
  };

  const handleView = async (att: OrderAttachment) => {
    try {
      setPreviewLoading(true);
      const token = localStorage.getItem('access_token');
      const res = await fetch(attachmentsApi.downloadUrl(orderId, att.id), {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error('Fetch failed');
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      setPreview({ att, url });
    } catch {
      message.error('Failed to open file');
    } finally {
      setPreviewLoading(false);
    }
  };

  return (
    <Card
      size="small"
      title={
        <Space>
          <PaperClipOutlined />
          <span>Attachments</span>
          <Tag>{attachments.length}</Tag>
        </Space>
      }
      extra={canUpload ? (
        <Upload beforeUpload={beforeUpload} showUploadList={false} multiple={false}>
          <Button
            type="primary"
            icon={<UploadOutlined />}
            loading={uploading}
            size="small"
          >
            Upload PDF / Image
          </Button>
        </Upload>
      ) : undefined}
    >
      <Typography.Paragraph type="secondary" style={{ fontSize: 12, marginBottom: 8 }}>
        Accepted: PDF, JPG, PNG, WEBP, GIF (max 10 MB).
        {!isAdmin && ' You do not have permission to delete or replace attachments.'}
      </Typography.Paragraph>

      {isLoading ? null : attachments.length === 0 ? (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="No attachments uploaded yet"
        />
      ) : (
        <List
          size="small"
          dataSource={attachments}
          renderItem={(att) => {
            const isImage = att.file_type === 'image';
            return (
              <List.Item
                key={att.id}
                actions={[
                  <Tooltip title="View" key="vw">
                    <Button
                      icon={<EyeOutlined />}
                      type="text"
                      onClick={() => handleView(att)}
                      loading={previewLoading}
                    />
                  </Tooltip>,
                  <Tooltip title="Download" key="dl">
                    <Button
                      icon={<DownloadOutlined />}
                      type="text"
                      onClick={() => handleDownload(att)}
                    />
                  </Tooltip>,
                  ...(isAdmin
                    ? [
                        <Tooltip title="Replace" key="rp">
                          <Button
                            icon={<SwapOutlined />}
                            type="text"
                            onClick={() => handleReplace(att)}
                            loading={
                              replaceMut.isPending && replaceMut.variables?.id === att.id
                            }
                          />
                        </Tooltip>,
                        <Popconfirm
                          key="del"
                          title="Delete this attachment?"
                          okType="danger"
                          okText="Delete"
                          onConfirm={() => deleteMut.mutate(att.id)}
                        >
                          <Tooltip title="Delete">
                            <Button
                              icon={<DeleteOutlined />}
                              type="text"
                              danger
                              loading={
                                deleteMut.isPending &&
                                deleteMut.variables === att.id
                              }
                            />
                          </Tooltip>
                        </Popconfirm>,
                      ]
                    : []),
                ]}
              >
                <List.Item.Meta
                  avatar={
                    isImage ? (
                      <FileImageOutlined
                        style={{ fontSize: 24, color: '#52c41a' }}
                      />
                    ) : (
                      <FilePdfOutlined
                        style={{ fontSize: 24, color: '#fa541c' }}
                      />
                    )
                  }
                  title={att.original_filename}
                  description={
                    <Space size="small" wrap>
                      <Tag color={isImage ? 'green' : 'volcano'}>
                        {att.file_type.toUpperCase()}
                      </Tag>
                      <span style={{ fontSize: 12, color: '#888' }}>
                        {formatBytes(att.size_bytes)}
                      </span>
                      <span style={{ fontSize: 12, color: '#888' }}>
                        Uploaded {dayjs(att.uploaded_at).format('DD MMM YYYY, HH:mm')}
                      </span>
                      {att.uploaded_by_name && (
                        <span style={{ fontSize: 12, color: '#888' }}>
                          by {att.uploaded_by_name}
                        </span>
                      )}
                    </Space>
                  }
                />
              </List.Item>
            );
          }}
        />
      )}

      <Modal
        title={preview?.att.original_filename || 'Preview'}
        open={!!preview}
        onCancel={() => setPreview(null)}
        width={isMobile ? '100vw' : '80vw'}
        style={{ top: isMobile ? 0 : 24, padding: 0, maxWidth: '100vw' }}
        bodyStyle={{ padding: 0, height: isMobile ? 'calc(100vh - 110px)' : '80vh', background: '#1f1f1f' }}
        footer={
          preview && (
            <Space>
              <Button icon={<DownloadOutlined />} onClick={() => handleDownload(preview.att)}>
                Download
              </Button>
              <Button onClick={() => setPreview(null)}>Close</Button>
            </Space>
          )
        }
        destroyOnClose
      >
        {preview && (
          preview.att.file_type === 'image' ? (
            <div style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'auto' }}>
              <img
                src={preview.url}
                alt={preview.att.original_filename}
                style={{ maxWidth: '100%', maxHeight: '100%', objectFit: 'contain' }}
              />
            </div>
          ) : (
            <iframe
              src={preview.url}
              title={preview.att.original_filename}
              style={{ border: 'none', width: '100%', height: '100%', background: 'white' }}
            />
          )
        )}
        {previewLoading && !preview && (
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
            <Spin />
          </div>
        )}
      </Modal>
    </Card>
  );
}
