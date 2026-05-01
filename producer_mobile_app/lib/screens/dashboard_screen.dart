import 'package:flutter/material.dart';
import '../api.dart';
import '../main.dart';
import 'login_screen.dart';

class DashboardScreen extends StatefulWidget {
  final ApiClient api;
  const DashboardScreen({super.key, required this.api});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  int _tabIndex = 0;
  bool _loading = false;
  List<dynamic> _products = [];
  List<dynamic> _orders = [];
  List<dynamic> _transactions = [];

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    setState(() => _loading = true);
    final results = await Future.wait([
      widget.api.products(),
      widget.api.orders(),
      widget.api.transactions(),
    ]);
    if (!mounted) return;
    setState(() {
      _products     = results[0];
      _orders       = results[1];
      _transactions = results[2];
      _loading      = false;
    });
  }

  Future<void> _logout() async {
    await widget.api.logout();
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => LoginScreen(api: widget.api)));
  }

  String get _revenue {
    double total = 0;
    for (final t in _transactions) {
      if ((t['status']?.toString() ?? '').toLowerCase().contains('complet')) {
        final raw = (t['amount']?.toString() ?? '0')
            .replaceAll('€', '')
            .replaceAll(',', '');
        total += double.tryParse(raw) ?? 0;
      }
    }
    return '€${total.toStringAsFixed(0)}';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: bg,
      appBar: AppBar(
        backgroundColor: card,
        automaticallyImplyLeading: false,
        title: const Text('Producer Portal',
            style: TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.bold,
                fontSize: 16)),
        actions: [
          if (_loading)
            const Padding(
              padding: EdgeInsets.symmetric(horizontal: 8),
              child: Center(
                child: SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(
                        strokeWidth: 2, color: accent)),
              ),
            ),
          IconButton(
              icon: const Icon(Icons.refresh, color: accent),
              tooltip: 'Refresh',
              onPressed: _loading ? null : _refresh),
          IconButton(
              icon: const Icon(Icons.logout, color: muted),
              tooltip: 'Sign out',
              onPressed: _logout),
        ],
      ),
      body: Column(
        children: [
          _StatsRow(
              products: _products.length,
              orders: _orders.length,
              revenue: _revenue),
          Expanded(
            child: IndexedStack(
              index: _tabIndex,
              children: [
                _ProductsTab(
                    products: _products,
                    api: widget.api,
                    onRefresh: _refresh),
                _OrdersTab(orders: _orders),
                _TransactionsTab(transactions: _transactions),
              ],
            ),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        backgroundColor: card,
        indicatorColor: const Color(0x331BC467),
        selectedIndex: _tabIndex,
        onDestinationSelected: (i) => setState(() => _tabIndex = i),
        destinations: const [
          NavigationDestination(
              icon: Icon(Icons.category_outlined),
              selectedIcon: Icon(Icons.category),
              label: 'Products'),
          NavigationDestination(
              icon: Icon(Icons.shopping_cart_outlined),
              selectedIcon: Icon(Icons.shopping_cart),
              label: 'Orders'),
          NavigationDestination(
              icon: Icon(Icons.receipt_outlined),
              selectedIcon: Icon(Icons.receipt_long),
              label: 'Transactions'),
        ],
      ),
    );
  }
}

// ── Stats row ─────────────────────────────────────────────────────────────────

class _StatsRow extends StatelessWidget {
  final int products, orders;
  final String revenue;
  const _StatsRow(
      {required this.products,
      required this.orders,
      required this.revenue});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Row(children: [
        _StatCard(label: 'PRODUCTS', value: '$products', icon: Icons.category_outlined),
        const SizedBox(width: 8),
        _StatCard(label: 'ORDERS',   value: '$orders',   icon: Icons.shopping_cart_outlined),
        const SizedBox(width: 8),
        _StatCard(label: 'REVENUE',  value: revenue,     icon: Icons.attach_money),
      ]),
    );
  }
}

class _StatCard extends StatelessWidget {
  final String label, value;
  final IconData icon;
  const _StatCard(
      {required this.label, required this.value, required this.icon});

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: card,
          border: Border.all(color: border),
          borderRadius: BorderRadius.circular(14),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, color: accent, size: 22),
            const SizedBox(height: 4),
            Text(value,
                style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                    color: Colors.white)),
            Text(label,
                style: const TextStyle(
                    fontSize: 9,
                    color: muted,
                    fontWeight: FontWeight.bold,
                    letterSpacing: 0.8)),
          ],
        ),
      ),
    );
  }
}

// ── Products tab ──────────────────────────────────────────────────────────────

class _ProductsTab extends StatelessWidget {
  final List<dynamic> products;
  final ApiClient api;
  final VoidCallback onRefresh;
  const _ProductsTab(
      {required this.products, required this.api, required this.onRefresh});

  Color _stockColor(int n) {
    if (n <= 0) return appErr;
    if (n <= 5) return const Color(0xFFFFD740);
    return const Color(0xFF80E27E);
  }

  void _showStockDialog(
      BuildContext context, String productId, int currentStock) {
    final ctrl = TextEditingController(text: '$currentStock');
    showDialog(
      context: context,
      builder: (_) => AlertDialog(
        backgroundColor: card,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        title: const Text('Update stock',
            style: TextStyle(
                color: Colors.white,
                fontSize: 15,
                fontWeight: FontWeight.bold)),
        content: TextField(
          controller: ctrl,
          keyboardType: TextInputType.number,
          style: const TextStyle(color: Colors.white),
          decoration: InputDecoration(
            labelText: 'Stock level',
            labelStyle: const TextStyle(color: muted),
            filled: true,
            fillColor: bg,
            border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(10),
                borderSide: const BorderSide(color: border)),
            enabledBorder: OutlineInputBorder(
                borderRadius: BorderRadius.circular(10),
                borderSide: const BorderSide(color: border)),
            focusedBorder: OutlineInputBorder(
                borderRadius: BorderRadius.circular(10),
                borderSide: const BorderSide(color: accent)),
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Cancel', style: TextStyle(color: muted))),
          FilledButton(
            onPressed: () async {
              final newStock =
                  (int.tryParse(ctrl.text) ?? currentStock).clamp(0, 99999);
              Navigator.pop(context);
              await api.updateStock(productId, newStock);
              onRefresh();
            },
            style:
                FilledButton.styleFrom(backgroundColor: accent, foregroundColor: bg),
            child: const Text('Save'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (products.isEmpty) {
      return const Center(
          child: Text('No products yet', style: TextStyle(color: muted)));
    }
    return ListView.separated(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      itemCount: products.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final p     = products[i] as Map<String, dynamic>;
        final stock = (p['stock'] as num?)?.toInt() ?? 0;
        final pid   = p['id']?.toString() ?? '';
        return Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            color: card,
            border: Border.all(color: border),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(p['name']?.toString() ?? '',
                        style: const TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                            color: Colors.white)),
                    Text(p['category']?.toString() ?? 'Uncategorised',
                        style: const TextStyle(fontSize: 11, color: muted)),
                  ],
                ),
              ),
              Text('$stock',
                  style: TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w800,
                      color: _stockColor(stock))),
              IconButton(
                icon: const Icon(Icons.edit_outlined, color: accent, size: 20),
                tooltip: 'Update stock',
                onPressed: () => _showStockDialog(context, pid, stock),
              ),
            ],
          ),
        );
      },
    );
  }
}

// ── Orders tab ────────────────────────────────────────────────────────────────

class _OrdersTab extends StatelessWidget {
  final List<dynamic> orders;
  const _OrdersTab({required this.orders});

  @override
  Widget build(BuildContext context) {
    if (orders.isEmpty) {
      return const Center(
          child: Text('No orders yet', style: TextStyle(color: muted)));
    }
    return ListView.separated(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      itemCount: orders.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final o      = orders[i] as Map<String, dynamic>;
        final id     = o['id']?.toString() ?? '';
        final date   = (o['date']?.toString() ?? '');
        final dateShort = date.length >= 10 ? date.substring(0, 10) : date;
        final total  = (o['total'] as num?)?.toDouble() ?? 0;
        return Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            color: card,
            border: Border.all(color: border),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(children: [
                Expanded(
                    child: Text(
                        '#${id.length >= 8 ? id.substring(0, 8) : id}…',
                        style: const TextStyle(fontSize: 11, color: muted))),
                StatusBadge(o['status']?.toString() ?? ''),
              ]),
              const SizedBox(height: 4),
              Row(children: [
                Expanded(
                    child: Text(o['customer']?.toString() ?? '—',
                        style: const TextStyle(
                            fontSize: 14, color: Colors.white))),
                Text('€${total.toStringAsFixed(2)}',
                    style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                        color: accent)),
              ]),
              Text(dateShort,
                  style: const TextStyle(fontSize: 11, color: muted)),
            ],
          ),
        );
      },
    );
  }
}

// ── Transactions tab ──────────────────────────────────────────────────────────

class _TransactionsTab extends StatelessWidget {
  final List<dynamic> transactions;
  const _TransactionsTab({required this.transactions});

  @override
  Widget build(BuildContext context) {
    if (transactions.isEmpty) {
      return const Center(
          child: Text('No transactions yet', style: TextStyle(color: muted)));
    }
    return ListView.separated(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      itemCount: transactions.length,
      separatorBuilder: (_, __) => const SizedBox(height: 8),
      itemBuilder: (context, i) {
        final t    = transactions[i] as Map<String, dynamic>;
        final date = (t['date']?.toString() ?? '');
        final dateShort = date.length >= 10 ? date.substring(0, 10) : date;
        return Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            color: card,
            border: Border.all(color: border),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(t['type']?.toString() ?? 'Sale',
                        style: const TextStyle(
                            fontSize: 13, color: Colors.white)),
                    Text(dateShort,
                        style: const TextStyle(fontSize: 11, color: muted)),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(t['amount']?.toString() ?? '—',
                      style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                          color: accent)),
                  const SizedBox(height: 4),
                  StatusBadge(t['status']?.toString() ?? ''),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}

// ── Status badge ──────────────────────────────────────────────────────────────

class StatusBadge extends StatelessWidget {
  final String status;
  const StatusBadge(this.status, {super.key});

  @override
  Widget build(BuildContext context) {
    final s = status.toLowerCase();
    final Color fg, bg2;
    if (s.contains('complet') || s.contains('deliver')) {
      fg = const Color(0xFF80E27E);
      bg2 = const Color(0xFF1A3D1E);
    } else if (s.contains('cancel') || s.contains('refund')) {
      fg = appErr;
      bg2 = const Color(0xFF3D1A1A);
    } else {
      fg = const Color(0xFFFFD740);
      bg2 = const Color(0xFF3D331A);
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
      decoration: BoxDecoration(
        color: bg2,
        border: Border.all(color: fg.withOpacity(0.33)),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Text(
        status.isEmpty ? '—' : status,
        style: TextStyle(
            fontSize: 11, color: fg, fontWeight: FontWeight.bold),
      ),
    );
  }
}
