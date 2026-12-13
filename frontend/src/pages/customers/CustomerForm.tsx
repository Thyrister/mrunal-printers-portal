import { useEffect } from 'react';
import { Card, Form, Input, Button, Typography, Row, Col, message, Spin } from 'antd';
import { useNavigate, useParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { customersApi } from '../../api/customers';
import { notifyMissingFields } from '../../utils/formValidation';

export default function CustomerForm() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const [form] = Form.useForm();
  const queryClient = useQueryClient();

  const { data: customer, isLoading } = useQuery({
    queryKey: ['customer', id],
    queryFn: () => customersApi.get(Number(id)),
    enabled: isEdit,
  });

  useEffect(() => {
    if (customer) form.setFieldsValue(customer);
  }, [customer, form]);

  const saveMut = useMutation({
    mutationFn: (values: Record<string, unknown>) =>
      isEdit ? customersApi.update(Number(id), values) : customersApi.create(values),
    onSuccess: () => {
      message.success(isEdit ? 'Customer updated' : 'Customer created');
      queryClient.invalidateQueries({ queryKey: ['customers'] });
      navigate('/customers');
    },
    onError: () => message.error('Failed to save customer'),
  });

  if (isEdit && isLoading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  return (
    <div>
      <Typography.Title level={4}>{isEdit ? 'Edit Customer' : 'New Customer'}</Typography.Title>
      <Card style={{ maxWidth: 800 }}>
        <Form form={form} layout="vertical" onFinish={(v) => saveMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="name" label="Name" rules={[{ required: true }]}>
                <Input placeholder="Customer / Contact person name" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="company_name" label="Company Name">
                <Input placeholder="Company name" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item
                name="phone"
                label="Phone"
                rules={[{ pattern: /^[0-9+\-\s]{7,20}$/, message: 'Enter a valid phone (digits, +, -, spaces only)' }]}
              >
                <Input placeholder="Phone number" inputMode="tel" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="email" label="Email" rules={[{ type: 'email', message: 'Invalid email' }]}>
                <Input placeholder="Email address" />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="contact_person" label="Contact Person">
                <Input placeholder="Contact person" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item
                name="gst_number"
                label="GST Number"
                normalize={(v) => (typeof v === 'string' ? v.toUpperCase() : v)}
                rules={[{ pattern: /^[0-9A-Z]{15}$/, message: 'GST must be 15 alphanumeric characters' }]}
              >
                <Input placeholder="15-character GSTIN" maxLength={15} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="address" label="Address">
            <Input.TextArea rows={2} placeholder="Address" />
          </Form.Item>
          <Row gutter={16}>
            <Col xs={24} sm={8}>
              <Form.Item name="city" label="City">
                <Input placeholder="City" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="state" label="State">
                <Input placeholder="State" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item
                name="zip_code"
                label="PIN Code"
                rules={[{ pattern: /^[0-9]{4,10}$/, message: 'PIN must be digits only' }]}
              >
                <Input placeholder="PIN Code" inputMode="numeric" maxLength={10} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item name="delivery_point" label="Delivery Point">
                <Input placeholder="Delivery point" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="transporter" label="Transporter">
                <Input placeholder="Transporter name" />
              </Form.Item>
            </Col>
          </Row>
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <Button onClick={() => navigate('/customers')}>Cancel</Button>
            <Button type="primary" htmlType="submit" loading={saveMut.isPending}>
              {isEdit ? 'Update' : 'Create'}
            </Button>
          </div>
        </Form>
      </Card>
    </div>
  );
}
