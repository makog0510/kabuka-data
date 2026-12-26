def stat(z):
    if len(z) < 30: return {'回数': len(z)}
    g, q = z.r[z.r > 0].sum(), -z.r[z.r <= 0].sum()
    return {'回数': len(z), '勝率': round((z.r > 0).mean() * 100, 1), '平均': round(z.r.mean() * 100, 2), 'PF': round(g / q, 2), '超過': round((z.r - z.m).mean() * 100, 2)}

