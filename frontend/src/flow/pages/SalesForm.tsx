import { useEffect } from 'react';
import {
  Card, Form, Input, InputNumber, Button, Row, Col, DatePicker, Typography, Space, message, Spin, Divider, Alert,
} from 'antd';
import { ArrowLeftOutlined, SendOutlined } from '@ant-design/icons';
import { useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import dayjs from 'dayjs';
import { enquiriesApi, type EnquiryPayload } from '../api.endpoints';
import { errorMessage } from '../api';

export default function SalesForm() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [form] = Form.useForm();

  const { data: enquiry, isLoading } = useQuery({
    queryKey: ['flow-enquiry', id],
    queryFn: () => enquiriesApi.get(Number(id)),
    enabled: isEdit,
  });

  useEffect(() => {
    if (!enquiry) return;
    form.setFieldsValue({
      ...enquiry,
      delivery_date: enquiry.delivery_date ? dayjs(enquiry.delivery_date) : null,
    });
  }, [enquiry, form]);

  const saveMut = useMutation({
    mutationFn: (values: Record<string, unknown>) => {
      const payload = {
        ...values,
        delivery_date: (values.delivery_date as dayjs.Dayjs | undefined)?.toISOString() || null,
      } as EnquiryPayload;
      return isEdit ? enquiriesApi.update(Number(id), payload) : enquiriesApi.create(payload);
    },
    onSuccess: () => {
      message.success(isEdit ? 'Enquiry updated' : 'Enquiry sent to Production Planning');
      qc.invalidateQueries({ queryKey: ['flow-enquiries'] });
      qc.invalidateQueries({ queryKey: ['flow-summary'] });
      navigate('/flow/sales');
    },
    onError: (e) => message.error(errorMessage(e, 'Could not save the enquiry')),
  });

  if (isEdit && isLoading) {
    return <div style={{ textAlign: 'center', padding: 60 }}><Spin size="large" /></div>;
  }

  const required = [{ required: true, message: 'Required' }];

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/flow/sales')}>Back</Button>
        <Typography.Title level={4} style={{ margin: 0 }}>
          {isEdit ? `Enquiry #${enquiry?.enquiry_number}` : 'New Sales Enquiry'}
        </Typography.Title>
      </Space>

      {enquiry?.status === 'approved' && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="This enquiry is already approved — edit the order in the main portal instead."
        />
      )}

      <Form
        form={form}
        layout="vertical"
        onFinish={(v) => saveMut.mutate(v)}
        initialValues={{ quantity: 1000 }}
        disabled={enquiry?.status === 'approved'}
      >
        <Card title="Required details" style={{ marginBottom: 16 }}>
          <Row gutter={16}>
            <Col xs={24} md={8}>
              <Form.Item name="customer_name" label="Name" rules={required}>
                <Input placeholder="Contact / customer name" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="company_name" label="Company Name" rules={required}>
                <Input placeholder="Company" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="job_name" label="Job Name" rules={required}>
                <Input placeholder="e.g. Antibiotic Mono Carton" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="size" label="Size" rules={required}>
                <Input placeholder="e.g. 18 x 24" />
              </Form.Item>
            </Col>
            <Col xs={24} md={8}>
              <Form.Item name="quantity" label="Quantity" rules={required}>
                <InputNumber min={1} style={{ width: '100%' }} placeholder="e.g. 20000" />
              </Form.Item>
            </Col>
          </Row>
        </Card>

        <Card title="Optional details" style={{ marginBottom: 16 }}>
          <Typography.Paragraph type="secondary" style={{ marginTop: -8 }}>
            Anything you know now saves Production Planning a call later — but none of it blocks you.
          </Typography.Paragraph>
          <Row gutter={16}>
            <Col xs={24} md={8}><Form.Item name="contact_person" label="Contact Person"><Input /></Form.Item></Col>
            <Col xs={24} md={8}><Form.Item name="phone" label="Phone"><Input /></Form.Item></Col>
            <Col xs={24} md={8}><Form.Item name="email" label="Email"><Input type="email" /></Form.Item></Col>
            <Col xs={24} md={8}><Form.Item name="city" label="City"><Input /></Form.Item></Col>
            <Col xs={24} md={8}><Form.Item name="delivery_date" label="Delivery Date"><DatePicker style={{ width: '100%' }} format="DD MMM YYYY" /></Form.Item></Col>
            <Col xs={24} md={8}><Form.Item name="rate" label="Rate (₹ per piece)"><InputNumber min={0} step={0.05} style={{ width: '100%' }} /></Form.Item></Col>
          </Row>
          <Divider style={{ margin: '4px 0 16px' }} />
          <Row gutter={16}>
            <Col xs={24} md={8}><Form.Item name="paper_type" label="Paper Type"><Input placeholder="e.g. Duplex" /></Form.Item></Col>
            <Col xs={24} md={8}><Form.Item name="gsm" label="GSM"><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} md={8}><Form.Item name="printing" label="Printing"><Input placeholder="e.g. 4+1 Col" /></Form.Item></Col>
            <Col xs={24} md={8}>
              <Form.Item
                name="cards_per_sheet"
                label="Cards per Sheet (UPS)"
                tooltip="Used to work out how many sheets the job needs"
              >
                <InputNumber min={1} max={100} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col xs={24}><Form.Item name="notes" label="Notes"><Input.TextArea rows={3} /></Form.Item></Col>
          </Row>
        </Card>

        <Space>
          <Button type="primary" htmlType="submit" icon={<SendOutlined />} loading={saveMut.isPending}>
            {isEdit ? 'Save Changes' : 'Submit to Production Planning'}
          </Button>
          <Button onClick={() => navigate('/flow/sales')}>Cancel</Button>
        </Space>
      </Form>
    </div>
  );
}
