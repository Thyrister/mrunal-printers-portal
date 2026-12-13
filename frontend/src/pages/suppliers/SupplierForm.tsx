import { useEffect } from 'react';
import { Card, Form, Input, Button, Typography, Row, Col, message, Spin, Select } from 'antd';
import { useNavigate, useParams } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { suppliersApi } from '../../api/suppliers';
import { inventoryApi } from '../../api/inventory';
import { useAuth } from '../../context/AuthContext';
import { notifyMissingFields } from '../../utils/formValidation';

// Phone: digits, +, -, spaces, 7–20 chars
const PHONE_RULE = {
  pattern: /^[0-9+\-\s]{7,20}$/,
  message: 'Enter a valid phone (digits, +, -, spaces only)',
};
// PIN: digits only
const ZIP_RULE = {
  pattern: /^[0-9]{4,10}$/,
  message: 'PIN/ZIP must be digits only',
};
// GST: 15-char alphanumeric uppercase (Indian GSTIN format, lenient)
const GST_RULE = {
  pattern: /^[0-9A-Z]{15}$/,
  message: 'GST must be 15 alphanumeric characters (uppercase)',
};

export default function SupplierForm() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const { can } = useAuth();
  const [form] = Form.useForm();
  const queryClient = useQueryClient();

  const { data: supplier, isLoading } = useQuery({
    queryKey: ['supplier', id],
    queryFn: () => suppliersApi.get(Number(id)),
    enabled: isEdit,
  });

  // Load materials for the multi-select
  const { data: materialsData } = useQuery({
    queryKey: ['materials', 'all-for-supplier'],
    queryFn: () => inventoryApi.list(),
    enabled: can('inventory.view'),
  });

  useEffect(() => {
    if (supplier) {
      form.setFieldsValue({
        ...supplier,
        material_ids: (supplier.materials || []).map((m) => m.id),
      });
    }
  }, [supplier, form]);

  const saveMut = useMutation({
    mutationFn: (values: Record<string, unknown>) => {
      // Normalise: empty arrays for unselected
      const payload = {
        ...values,
        material_ids: (values.material_ids as number[]) || [],
      };
      return isEdit ? suppliersApi.update(Number(id), payload) : suppliersApi.create(payload);
    },
    onSuccess: () => {
      message.success(isEdit ? 'Supplier updated' : 'Supplier created');
      queryClient.invalidateQueries({ queryKey: ['suppliers'] });
      navigate('/suppliers');
    },
    onError: (e: any) => {
      const detail = e?.response?.data?.detail;
      const msg = Array.isArray(detail)
        ? detail.map((d: any) => `${(d.loc || []).join('.')}: ${d.msg}`).join('; ')
        : (typeof detail === 'string' ? detail : 'Failed to save supplier');
      message.error(msg);
    },
  });

  if (isEdit && isLoading) return <Spin style={{ display: 'block', margin: '100px auto' }} />;

  const materialOptions = (materialsData || []).map((m) => ({
    label: m.unit ? `${m.name} (${m.unit})` : m.name,
    value: m.id,
  }));

  return (
    <div>
      <Typography.Title level={4}>{isEdit ? 'Edit Supplier' : 'New Supplier'}</Typography.Title>
      <Card style={{ maxWidth: 800 }}>
        <Form form={form} layout="vertical" onFinish={(v) => saveMut.mutate(v)} onFinishFailed={notifyMissingFields()}>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item
                name="name"
                label="Name"
                rules={[{ required: true, message: 'Name is required', whitespace: true }]}
              >
                <Input placeholder="Supplier / contact name" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="company_name" label="Company Name">
                <Input placeholder="Company name" maxLength={255} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={16}>
            <Col xs={24} sm={12}>
              <Form.Item
                name="phone"
                label="Phone"
                rules={[
                  { required: true, message: 'Phone is required' },
                  PHONE_RULE,
                ]}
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
              <Form.Item
                name="gst_number"
                label="GST Number"
                normalize={(v) => (typeof v === 'string' ? v.toUpperCase() : v)}
                rules={[GST_RULE]}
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
              <Form.Item
                name="city"
                label="City"
                rules={[{ required: true, message: 'City is required', whitespace: true }]}
              >
                <Input placeholder="City" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="state" label="State">
                <Input placeholder="State" />
              </Form.Item>
            </Col>
            <Col xs={24} sm={8}>
              <Form.Item name="zip_code" label="PIN Code" rules={[ZIP_RULE]}>
                <Input placeholder="PIN Code" inputMode="numeric" maxLength={10} />
              </Form.Item>
            </Col>
          </Row>

          <Typography.Title level={5} style={{ marginTop: 8 }}>What does this supplier sell?</Typography.Title>
          <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
            Optional. Used to filter suppliers by what they supply.
          </Typography.Text>
          <Form.Item name="material_ids" label="Inventory Items">
            <Select
              mode="multiple"
              allowClear
              showSearch
              optionFilterProp="label"
              placeholder="Add inventory items this supplier sells"
              options={materialOptions}
            />
          </Form.Item>

          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <Button onClick={() => navigate('/suppliers')}>Cancel</Button>
            <Button type="primary" htmlType="submit" loading={saveMut.isPending}>
              {isEdit ? 'Update' : 'Create'}
            </Button>
          </div>
        </Form>
      </Card>
    </div>
  );
}
