import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'core/api_client.dart';
import 'core/auth_controller.dart';
import 'core/secure_storage.dart';
import 'core/theme.dart';
import 'screens/alerts_screen.dart';
import 'screens/cases_screen.dart';
import 'screens/customer_dashboard_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/login_screen.dart';
import 'screens/notifications_screen.dart';
import 'screens/onboarding_screen.dart';
import 'screens/security_settings_screen.dart';
import 'screens/splash_screen.dart';
import 'screens/trace_screen.dart';
import 'screens/transactions_intel_screen.dart';
import 'widgets/artha_widgets.dart';

enum AppFlowStage { splash, onboarding, login }

void main() {
  final api = ArthaApiClient();
  final auth = AuthController(
    api: api,
    tokenStore: FlutterSecureStorageStore(),
  );
  runApp(ArthaMobileApp(auth: auth));
}

class ArthaMobileApp extends StatefulWidget {
  final AuthController auth;
  final AppFlowStage initialStage;

  const ArthaMobileApp({
    super.key,
    required this.auth,
    this.initialStage = AppFlowStage.splash,
  });

  @override
  State<ArthaMobileApp> createState() => _ArthaMobileAppState();
}

class _ArthaMobileAppState extends State<ArthaMobileApp> {
  late AppFlowStage _stage;
  bool _splashCompleted = false;

  @override
  void initState() {
    super.initState();
    _stage = widget.initialStage;
    unawaited(_initSession());
  }

  Future<void> _initSession() async {
    await widget.auth.restoreSession();
    if (!mounted) return;
    if (!widget.auth.isAuthenticated &&
        _splashCompleted &&
        _stage == AppFlowStage.splash) {
      setState(() => _stage = AppFlowStage.onboarding);
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ARTHA',
      debugShowCheckedModeBanner: false,
      theme: buildArthaTheme(),
      home: AnimatedBuilder(
        animation: widget.auth,
        builder: (context, _) {
          if (widget.auth.isAuthenticated) {
            if (!widget.auth.isAnalystOrAdmin) {
              return CustomerDashboardScreen(auth: widget.auth);
            }
            if (widget.auth.mfaEnrollmentRequired) {
              return SecuritySettingsScreen(
                auth: widget.auth,
                mandatoryEnrollmentGate: true,
              );
            }
            return ArthaHomeShell(auth: widget.auth);
          }
          switch (_stage) {
            case AppFlowStage.splash:
              return SplashScreen(
                onFinished: () {
                  _splashCompleted = true;
                  if (!widget.auth.isRestoringSession && !widget.auth.isAuthenticated) {
                    setState(() => _stage = AppFlowStage.onboarding);
                  }
                },
              );
            case AppFlowStage.onboarding:
              return OnboardingScreen(
                onComplete: () => setState(() => _stage = AppFlowStage.login),
              );
            case AppFlowStage.login:
              return LoginScreen(auth: widget.auth);
          }
        },
      ),
    );
  }
}

class ArthaHomeShell extends StatefulWidget {
  final AuthController auth;
  const ArthaHomeShell({super.key, required this.auth});

  @override
  State<ArthaHomeShell> createState() => _ArthaHomeShellState();
}

class _ArthaHomeShellState extends State<ArthaHomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    final user = widget.auth.user!;
    final isTablet = MediaQuery.of(context).size.width >= 720;

    final pages = [
      DashboardScreen(auth: widget.auth),
      AlertsScreen(auth: widget.auth),
      CasesScreen(auth: widget.auth),
      TransactionsIntelScreen(auth: widget.auth),
      TraceScreen(auth: widget.auth),
    ];

    const titles = [
      'Overview',
      'Alerts',
      'Investigations',
      'Tx & INTEL',
      'TRACE Graph',
    ];

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(titles[_index],
                style:
                    const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
            Text(
              '${user.displayName ?? user.email ?? 'Analyst'} · ${user.role.toUpperCase()}',
              style: const TextStyle(fontSize: 11, color: Color(0xFFCFE9FF)),
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.security_outlined),
            tooltip: 'Security & MFA',
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => SecuritySettingsScreen(auth: widget.auth),
                ),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.notifications_outlined),
            tooltip: 'Notifications',
            onPressed: () {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => NotificationsScreen(auth: widget.auth),
                ),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.logout),
            tooltip: 'Sign out',
            onPressed: () async {
              final ok = await confirmActionDialog(
                context,
                title: 'Sign out',
                body: 'Revoke refresh session and clear encrypted tokens?',
                confirmLabel: 'Sign out',
              );
              if (ok) {
                await widget.auth.logout();
              }
            },
          ),
        ],
      ),
      body: isTablet
          ? Row(
              children: [
                NavigationRail(
                  selectedIndex: _index,
                  onDestinationSelected: (i) => setState(() => _index = i),
                  labelType: NavigationRailLabelType.all,
                  destinations: const [
                    NavigationRailDestination(
                      icon: Icon(Icons.dashboard_outlined),
                      label: Text('Overview'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.notifications_active_outlined),
                      label: Text('Alerts'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.folder_outlined),
                      label: Text('Cases'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.radar),
                      label: Text('Tx & INTEL'),
                    ),
                    NavigationRailDestination(
                      icon: Icon(Icons.hub_outlined),
                      label: Text('TRACE'),
                    ),
                  ],
                ),
                const VerticalDivider(width: 1),
                Expanded(child: pages[_index]),
              ],
            )
          : pages[_index],
      bottomNavigationBar: isTablet
          ? null
          : NavigationBar(
              selectedIndex: _index,
              onDestinationSelected: (i) => setState(() => _index = i),
              destinations: const [
                NavigationDestination(
                  icon: Icon(Icons.dashboard_outlined),
                  label: 'Overview',
                ),
                NavigationDestination(
                  icon: Icon(Icons.notifications_active_outlined),
                  label: 'Alerts',
                ),
                NavigationDestination(
                  icon: Icon(Icons.folder_outlined),
                  label: 'Cases',
                ),
                NavigationDestination(
                  icon: Icon(Icons.radar),
                  label: 'INTEL',
                ),
                NavigationDestination(
                  icon: Icon(Icons.hub_outlined),
                  label: 'TRACE',
                ),
              ],
            ),
    );
  }
}
