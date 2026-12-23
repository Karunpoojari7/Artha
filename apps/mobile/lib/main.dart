import 'package:material_ui/material_ui.dart';

import 'core/api_client.dart';
import 'core/auth_controller.dart';
import 'core/secure_storage.dart';
import 'core/theme.dart';
import 'screens/alerts_screen.dart';
import 'screens/cases_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/login_screen.dart';
import 'screens/notifications_screen.dart';
import 'screens/trace_screen.dart';
import 'screens/transactions_intel_screen.dart';
import 'widgets/artha_widgets.dart';

void main() {
  final api = ArthaApiClient();
  final auth = AuthController(
    api: api,
    tokenStore: FlutterSecureStorageStore(),
  );
  runApp(ArthaMobileApp(auth: auth));
}

class ArthaMobileApp extends StatelessWidget {
  final AuthController auth;
  const ArthaMobileApp({super.key, required this.auth});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ARTHA Analyst Mobile',
      debugShowCheckedModeBanner: false,
      theme: buildArthaTheme(),
      home: AnimatedBuilder(
        animation: auth,
        builder: (context, _) {
          if (!auth.isAuthenticated) {
            return LoginScreen(auth: auth);
          }
          return ArthaHomeShell(auth: auth);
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
            Text(titles[_index], style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
            Text(
              '${user.displayName ?? user.email ?? 'Analyst'} · ${user.role.toUpperCase()}',
              style: const TextStyle(fontSize: 11, color: Color(0xFF94A3B8)),
            ),
          ],
        ),
        actions: [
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
                    NavigationRailDestination(icon: Icon(Icons.dashboard_outlined), label: Text('Overview')),
                    NavigationRailDestination(icon: Icon(Icons.warning_amber_outlined), label: Text('Alerts')),
                    NavigationRailDestination(icon: Icon(Icons.work_outline), label: Text('Cases')),
                    NavigationRailDestination(icon: Icon(Icons.analytics_outlined), label: Text('Tx/INTEL')),
                    NavigationRailDestination(icon: Icon(Icons.hub_outlined), label: Text('TRACE')),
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
                NavigationDestination(icon: Icon(Icons.dashboard_outlined), label: 'Overview'),
                NavigationDestination(icon: Icon(Icons.warning_amber_outlined), label: 'Alerts'),
                NavigationDestination(icon: Icon(Icons.work_outline), label: 'Cases'),
                NavigationDestination(icon: Icon(Icons.analytics_outlined), label: 'Tx/INTEL'),
                NavigationDestination(icon: Icon(Icons.hub_outlined), label: 'TRACE'),
              ],
            ),
    );
  }
}
