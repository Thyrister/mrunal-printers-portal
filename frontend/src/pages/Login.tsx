import { useState } from 'react';
import { Form, Input, Button, Typography, message } from 'antd';
import { MailOutlined, LockOutlined, ExperimentOutlined, ArrowRightOutlined } from '@ant-design/icons';
import { useAuth } from '../context/AuthContext';
import { FLOW_ENABLED } from '../flow/enabled';
import { useNavigate, Navigate } from 'react-router-dom';

export default function Login() {
  const [loading, setLoading] = useState(false);
  const { login, user } = useAuth();
  const navigate = useNavigate();

  if (user) return <Navigate to="/" replace />;

  const onFinish = async (values: { email: string; password: string }) => {
    setLoading(true);
    try {
      await login(values.email, values.password);
      message.success('Welcome back!');
      navigate('/');
    } catch (err: any) {
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail;
      let msg = 'Unable to sign in. Please try again.';
      if (status === 401) {
        msg = 'Incorrect email or password. Please check your credentials and try again.';
      } else if (status === 403) {
        msg = typeof detail === 'string' ? detail : 'Your account has been deactivated. Please contact your administrator.';
      } else if (status === 429) {
        msg = 'Too many login attempts. Please wait a minute before trying again.';
      } else if (typeof detail === 'string' && detail) {
        msg = detail;
      } else if (!err?.response) {
        msg = 'Cannot reach the server. Please check your internet connection.';
      }
      message.error(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        background: '#F5EDE0',
        fontFamily: "'Poppins', sans-serif",
        padding: 24,
        position: 'relative',
        overflow: 'hidden',
      }}
    >
      {/* Subtle decorative circles */}
      <div style={{
        position: 'absolute', top: -120, right: -120, width: 400, height: 400,
        borderRadius: '50%', background: 'rgba(139, 111, 71, 0.06)',
      }} />
      <div style={{
        position: 'absolute', bottom: -80, left: -80, width: 300, height: 300,
        borderRadius: '50%', background: 'rgba(139, 111, 71, 0.04)',
      }} />

      <div
        style={{
          width: '100%',
          maxWidth: 440,
          background: '#FFFBF5',
          borderRadius: 24,
          padding: '52px 44px 44px',
          boxShadow: '0 8px 40px rgba(139, 111, 71, 0.1), 0 1px 3px rgba(139, 111, 71, 0.06)',
          border: '1px solid #E8DDD0',
          position: 'relative',
          zIndex: 1,
        }}
      >
        {/* Logo & branding */}
        <div style={{ textAlign: 'center', marginBottom: 40 }}>
          <div style={{
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            width: 110,
            height: 110,
            borderRadius: 24,
            background: '#F5EDE0',
            marginBottom: 20,
            border: '1px solid #E8DDD0',
          }}>
            <img
              src="/logo.png"
              alt="Mrunal Printers"
              style={{
                width: 80,
                height: 80,
                objectFit: 'contain',
              }}
            />
          </div>
          <Typography.Title level={3} style={{
            margin: '0 0 6px',
            fontWeight: 700,
            fontFamily: "'Poppins', sans-serif",
            color: '#3D2B1F',
            letterSpacing: '-0.3px',
          }}>
            Mrunal Printers
          </Typography.Title>
          <Typography.Text style={{ fontSize: 14, color: '#8B7355' }}>
            Sign in to your business portal
          </Typography.Text>
        </div>

        <Form layout="vertical" onFinish={onFinish} autoComplete="off" size="large">
          <Form.Item
            name="email"
            label={<span style={{ fontWeight: 500, color: '#5C4A3A' }}>Email</span>}
            rules={[{ required: true, type: 'email', message: 'Enter a valid email' }]}
          >
            <Input
              prefix={<MailOutlined style={{ color: '#B8A690' }} />}
              placeholder="you@example.com"
              style={{
                borderRadius: 12,
                height: 50,
                border: '1.5px solid #E8DDD0',
                background: '#FFFFFF',
                fontSize: 14,
              }}
              styles={{ input: { color: '#1a1005', WebkitTextFillColor: '#1a1005' } }}
            />
          </Form.Item>
          <Form.Item
            name="password"
            label={<span style={{ fontWeight: 500, color: '#5C4A3A' }}>Password</span>}
            rules={[{ required: true, message: 'Enter your password' }]}
          >
            <Input.Password
              prefix={<LockOutlined style={{ color: '#B8A690' }} />}
              placeholder="Enter password"
              style={{
                borderRadius: 12,
                height: 50,
                border: '1.5px solid #E8DDD0',
                background: '#FFFFFF',
                fontSize: 14,
              }}
              styles={{ input: { color: '#1a1005', WebkitTextFillColor: '#1a1005' } }}
            />
          </Form.Item>
          <Form.Item style={{ marginBottom: 0, marginTop: 12 }}>
            <Button
              type="primary"
              htmlType="submit"
              loading={loading}
              block
              style={{
                height: 50,
                borderRadius: 12,
                fontSize: 16,
                fontWeight: 600,
                fontFamily: "'Poppins', sans-serif",
                background: '#8B6F47',
                border: 'none',
                boxShadow: '0 4px 14px rgba(139, 111, 71, 0.3)',
                letterSpacing: '0.3px',
              }}
            >
              Sign In
            </Button>
          </Form.Item>
        </Form>

        {/* Entry point to the new department flow — no sign-in needed while
            the approach is still being finalized. */}
        {FLOW_ENABLED && (
        <div style={{ marginTop: 28 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16 }}>
            <div style={{ flex: 1, height: 1, background: '#E8DDD0' }} />
            <Typography.Text style={{ fontSize: 12, color: '#B8A690' }}>or</Typography.Text>
            <div style={{ flex: 1, height: 1, background: '#E8DDD0' }} />
          </div>
          <Button
            block
            icon={<ExperimentOutlined />}
            onClick={() => navigate('/flow')}
            style={{
              height: 48,
              borderRadius: 12,
              fontSize: 14,
              fontWeight: 600,
              fontFamily: "'Poppins', sans-serif",
              color: '#6B4E2E',
              background: '#F5EDE0',
              border: '1.5px dashed #C9B393',
            }}
          >
            Try the New Order Flow <ArrowRightOutlined />
          </Button>
          <Typography.Paragraph
            style={{ fontSize: 11, color: '#B8A690', textAlign: 'center', margin: '10px 0 0' }}
          >
            Sales → Production Planning → Purchasing. Preview, no sign-in required.
          </Typography.Paragraph>
        </div>
        )}

        <div style={{ textAlign: 'center', marginTop: 28 }}>
          <Typography.Text style={{ fontSize: 12, color: '#B8A690' }}>
            &copy; {new Date().getFullYear()} Mrunal Printers. All rights reserved.
          </Typography.Text>
        </div>
      </div>
    </div>
  );
}
