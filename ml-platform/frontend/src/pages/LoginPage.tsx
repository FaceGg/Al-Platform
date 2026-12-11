import { App as AntApp, Form, Input, Button, Card, Typography } from "antd";
import { UserOutlined, LockOutlined, ThunderboltOutlined } from "@ant-design/icons";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { login } from "../api/auth";
import { formatApiError } from "../api/client";
import { ensureFreshBundle } from "../utils/buildVersion";
import { useTheme } from "../stores/themeContext";

const { Title, Text } = Typography;

// 只允许站内路径，拦截协议相对地址等开放重定向
function resolveRedirectTarget(redirect: string | null): string {
  if (redirect && redirect.startsWith("/") && !redirect.startsWith("//")) return redirect;
  return "/";
}

export default function LoginPage() {
  const { message } = AntApp.useApp();
  const { theme } = useTheme();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const onFinish = async (values: { username: string; password: string }) => {
    try {
      const result = await login(values.username, values.password);
      localStorage.setItem("token", result.access_token);
      localStorage.setItem("userId", result.user_id);
      localStorage.setItem("username", values.username);
      localStorage.setItem("role", result.role);
      // 升级热切换：标签页驻留旧包（升级前已打开）时，登录先整页重载换
      // 新包再进首页——否则页内路由停在旧界面、须手动刷新（r20 现场实证）
      await ensureFreshBundle();
      message.success("登录成功");
      navigate(resolveRedirectTarget(searchParams.get("redirect")));
    } catch (error: any) {
      if (error?.response?.status === 429) {
        message.error("登录尝试过于频繁，请稍后再试");
      } else if (error?.response?.status === 401) {
        message.error("用户名或密码错误");
      } else {
        message.error(formatApiError(error, "登录失败，请检查服务状态"));
      }
    }
  };

  return (
    <main className="auth-screen" data-theme={theme}>
      <Card className="auth-card" styles={{ body: { padding: "42px 38px" } }}>
        <div className="auth-heading">
          <div className="auth-mark">
            <ThunderboltOutlined />
          </div>
          <Title level={3}>灵工</Title>
          <Text type="secondary">工业智能平台</Text>
        </div>

        <Form onFinish={onFinish} size="large" autoComplete="off">
          <Form.Item name="username" rules={[{ required: true, message: "请输入用户名" }]}>
            <Input prefix={<UserOutlined />} placeholder="用户名" className="auth-input" autoComplete="username" />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, message: "请输入密码" }]}>
            <Input.Password prefix={<LockOutlined />} placeholder="密码" className="auth-input" autoComplete="current-password" />
          </Form.Item>
          <Form.Item style={{ marginBottom: 12 }}>
            <Button type="primary" htmlType="submit" block className="auth-submit">登录</Button>
          </Form.Item>
          <div className="auth-link">
            <Text type="secondary">还没有账号？ <Link to="/register">立即注册</Link></Text>
          </div>
        </Form>
      </Card>
    </main>
  );
}
