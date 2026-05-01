import 'package:flutter/material.dart';
import 'api.dart';
import 'screens/login_screen.dart';
import 'screens/dashboard_screen.dart';

// ── Colour palette ────────────────────────────────────────────────────────────
const bg     = Color(0xFF0E1A12);
const card   = Color(0xFF16241A);
const accent = Color(0xFF1BC467);
const border = Color(0xFF2A3D2E);
const muted  = Color(0xFF7A9A82);
const appErr = Color(0xFFFF8A80);

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final api = ApiClient();
  await api.init();
  runApp(IrishGrownProducerApp(api: api));
}

class IrishGrownProducerApp extends StatelessWidget {
  final ApiClient api;
  const IrishGrownProducerApp({super.key, required this.api});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Irish Grown Producer',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorSchemeSeed: accent,
        brightness: Brightness.dark,
        scaffoldBackgroundColor: bg,
        useMaterial3: true,
      ),
      home: _SplashRouter(api: api),
    );
  }
}

// Checks for a persisted session on startup and routes accordingly.
class _SplashRouter extends StatefulWidget {
  final ApiClient api;
  const _SplashRouter({required this.api});

  @override
  State<_SplashRouter> createState() => _SplashRouterState();
}

class _SplashRouterState extends State<_SplashRouter> {
  @override
  void initState() {
    super.initState();
    _route();
  }

  Future<void> _route() async {
    final me = await widget.api.me();
    if (!mounted) return;
    final next = (me['logged_in'] == true && me['user_type'] == 'producer')
        ? DashboardScreen(api: widget.api)
        : LoginScreen(api: widget.api);
    Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => next));
  }

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      body: Center(child: CircularProgressIndicator(color: accent)),
    );
  }
}
