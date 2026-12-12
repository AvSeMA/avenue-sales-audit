-- Standalone read-only PostgreSQL reference; synthetic data only.
WITH deals(id, day, budget, area, primary_service) AS (
 VALUES ('a', DATE '2026-03-02', 100.10::numeric, 10::numeric, 'clean'),
 ('b', DATE '2026-03-02', 200.20, 20, 'chemical'),
 ('p', DATE '2026-03-01', 100.10, 10, 'clean')
), addons(id, service, amount) AS (VALUES ('a','extra',10.10::numeric)),
current_deals AS (SELECT * FROM deals WHERE day >= DATE '2026-03-02' AND day < DATE '2026-03-03'),
prior AS (SELECT count(*) n,sum(budget) b,avg(budget) a FROM deals WHERE day=DATE '2026-03-01'),
totals AS (SELECT count(*) n,sum(budget) b,avg(budget) a,sum(area) area_sum,avg(area) area_avg,
 sum(budget) FILTER (WHERE area>0)/nullif(sum(area) FILTER (WHERE area>0 AND budget IS NOT NULL),0) per_area,
 count(*) FILTER (WHERE EXISTS (SELECT 1 FROM addons x WHERE x.id=d.id)) with_addons,
 avg(budget) FILTER (WHERE EXISTS (SELECT 1 FROM addons x WHERE x.id=d.id)) avg_with,
 avg(budget) FILTER (WHERE NOT EXISTS (SELECT 1 FROM addons x WHERE x.id=d.id)) avg_without FROM current_deals d),
extra AS (SELECT count(DISTINCT (x.id,x.service)) n,sum(x.amount) b FROM addons x JOIN current_deals d USING(id))
SELECT jsonb_build_object('1',t.n,'2',t.b,'3',t.n,'4',t.b,'5',t.a,'6',t.n,'7',t.b,'8',t.a,
 '9',t.n,'10',t.b,'11',t.a,'12',0,'13',0,'14',NULL,'15',NULL,
 '21',t.area_sum,'22',t.area_avg,'23',t.per_area,'24',t.with_addons,'25',e.n,'27',e.b,
 '28',100*t.with_addons::numeric/nullif(t.n,0),'29',t.avg_with,'30',t.avg_without,
 '31',t.avg_with-t.avg_without,'32',100*e.b/nullif(t.b,0),'33',t.b-p.b,
 '34',100*(t.b-p.b)/nullif(p.b,0),'35',100*(t.a-p.a)/nullif(p.a,0),
 '36',100*(t.n-p.n)::numeric/nullif(p.n,0),'37',t.b) AS scalar_metrics,
 (SELECT jsonb_object_agg(primary_service,jsonb_build_object('16',n,'17',b,'18',a,'19',100*n::numeric/nullif(t.n,0),'20',100*b/nullif(t.b,0))) FROM (SELECT primary_service,count(*) n,sum(budget) b,avg(budget) a FROM current_deals GROUP BY primary_service) g) AS primary_metrics,
 (SELECT jsonb_object_agg(service,n) FROM (SELECT service,count(DISTINCT x.id) n FROM addons x JOIN current_deals d USING(id) GROUP BY service) g) AS metric_26
FROM totals t CROSS JOIN prior p CROSS JOIN extra e;
