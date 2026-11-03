-- SOAT que vencen en noviembre de 2026 (de SOAT_recordatorios.xlsx): 37 con celular válido.
-- 1) Los guarda/actualiza en crm_soat. 2) Los deja en la bandeja de Jesús Mazo (573103897969):
--    el bot se los entrega de a 5 cuando él abra la conversación (escriba al bot o toque
--    "Ver recordatorios" en la plantilla diaria). Requiere haber corrido antes crm_soat.sql.
begin;
with src(plate, owner_name, owner_phone, insurer, policy_number, end_date) as (values
  ('YCT68D', 'Sonia Elena Cortes Garcia', '573242773543', 'AXA Colpatria', '3468519600', date '2026-11-11'),
  ('AZX08A', 'Mario Ayubi Molina', '573136953861', 'AXA Colpatria', '3469040200', date '2026-11-12'),
  ('MTV888', 'Juan Pablo Garces Castro', '573013539776', 'AXA Colpatria', '3468986400', date '2026-11-12'),
  ('OSB70D', 'Juan Rodrigo Uribe Ruiz', '573113577465', 'AXA Colpatria', '3468493400', date '2026-11-12'),
  ('FSX533', 'Sara Isabel Castaño Bolivar', '573506609708', 'AXA Colpatria', '3470286000', date '2026-11-14'),
  ('GPV12E', 'Daniel Mauricio Correa Vallejo', '573008424921', 'AXA Colpatria', '3469986700', date '2026-11-14'),
  ('JOP513', 'Julian Valencia Posada', '573164091304', 'AXA Colpatria', '3470827600', date '2026-11-15'),
  ('KHO159', 'Carlos Alberto Villada Escobar', '573197667226', 'AXA Colpatria', '3469294100', date '2026-11-16'),
  ('TMZ482', 'Jorge Ivan Giraldo del Toro', '573184560106', 'AXA Colpatria', '3468421600', date '2026-11-16'),
  ('EKT625', 'Yuli Paulina Lengua Cantero', '573116536152', 'AXA Colpatria', '3471260300', date '2026-11-18'),
  ('IAU466', 'Sorelly Vahos Villada', '573174019645', 'AXA Colpatria', '3468865700', date '2026-11-18'),
  ('IAY381', 'Cristhian Camilo Berrio Vahos', '573167535906', 'AXA Colpatria', '3468867400', date '2026-11-18'),
  ('KAE904', 'Juan Diego Restrepo Restrepo', '573148188310', 'AXA Colpatria', '3471188600', date '2026-11-19'),
  ('IAS237', 'Mario de Jesus Alvarez Betancur', '573007867044', 'AXA Colpatria', '3471989600', date '2026-11-20'),
  ('MOR958', 'Santiago Rivera Zambrano', '573127331739', 'AXA Colpatria', '3471839300', date '2026-11-21'),
  ('TMU973', 'Nicolas Alberto Vanegas Gallego', '573175480699', 'AXA Colpatria', '3473075000', date '2026-11-21'),
  ('CUM127', 'Juan Jose Hincapie Gallego', '573176418290', 'AXA Colpatria', '3473038200', date '2026-11-22'),
  ('GMN95F', 'William Andres Sanchez Zapata', '573046517946', 'AXA Colpatria', '3473512200', date '2026-11-22'),
  ('HFL140', 'Carlos Alberto Ramirez Rincon', '573015904346', 'AXA Colpatria', '3473616600', date '2026-11-22'),
  ('KHZ121', 'Bibiana Maria Parra Montoya', '573122518346', 'AXA Colpatria', '3473831800', date '2026-11-22'),
  ('MVQ177', 'Yudit Julio Baron', '573128702544', 'AXA Colpatria', '3473368900', date '2026-11-22'),
  ('CXL490', 'Maria Beatriz Zuluaga Duque', '573053922920', 'AXA Colpatria', '3473998100', date '2026-11-23'),
  ('BDF245', 'Alvaro Moreno Arroyave', '573104148913', 'AXA Colpatria', '3474493500', date '2026-11-24'),
  ('DBL456', 'Paula Andrea Velasquez Ortega', '573233795295', 'AXA Colpatria', '3474217700', date '2026-11-24'),
  ('HHF89H', 'Juan Pablo Moreno Bedoya', '573177854194', 'AXA Colpatria', '3474541100', date '2026-11-24'),
  ('BWU632', 'Bertha Mery Pelaez Cespedes', '573104057801', 'AXA Colpatria', '3467389500', date '2026-11-25'),
  ('XLC43E', 'Daniel Andres Lopez Estrada', '573187587342', 'AXA Colpatria', '3474902000', date '2026-11-25'),
  ('DEW037', 'Maria Patricia Jaramillo Gonzalez', '573053042639', 'AXA Colpatria', '3476517100', date '2026-11-28'),
  ('IHT468', 'Juan Sebastian Ceballos Vasquez', '573022828243', 'AXA Colpatria', '3476862500', date '2026-11-28'),
  ('PQS21C', 'Juan Rodrigo Uribe Ruiz', '573113577465', 'AXA Colpatria', '3468505100', date '2026-11-28'),
  ('PQS22C', 'Juan Rodrigo Uribe Ruiz', '573113577465', 'AXA Colpatria', '3468498500', date '2026-11-28'),
  ('CUA52E', 'Laura Marcela Marin Gonzalez', '573146557271', 'AXA Colpatria', '3477101900', date '2026-11-29'),
  ('HNV314', 'Silvia Elena Garcia Aguirre', '573007474235', 'AXA Colpatria', '3476494800', date '2026-11-29'),
  ('LKM124', 'Inversiones Restrepo Valencia SAS', '573136456491', 'AXA Colpatria', '3477076600', date '2026-11-29'),
  ('LKM127', 'Inversiones Restrepo Valencia SAS', '573136456491', 'AXA Colpatria', '3477074400', date '2026-11-29'),
  ('MOS443', 'Orfa del Socorro Lopera Montoya', '573104616459', 'AXA Colpatria', '3469258200', date '2026-11-29'),
  ('ELM987', 'Daniel Velasquez Alzate', '573054409699', 'AXA Colpatria', '3474762900', date '2026-11-30')
), up as (
  insert into crm_soat (plate, owner_name, owner_phone, insurer, policy_number, end_date, created_by)
  select plate, owner_name, owner_phone, insurer, policy_number, end_date, 'excel-noviembre' from src
  on conflict (plate, end_date) do update set
    owner_name = coalesce(crm_soat.owner_name, excluded.owner_name),
    owner_phone = coalesce(crm_soat.owner_phone, excluded.owner_phone),
    insurer = coalesce(crm_soat.insurer, excluded.insurer),
    policy_number = coalesce(crm_soat.policy_number, excluded.policy_number),
    updated_at = now()
  returning id
)
insert into crm_advisor_outbox (advisor, soat_id)
select '573103897969', id from up
on conflict (advisor, soat_id) do nothing;

select count(*) as en_bandeja_de_jesus from crm_advisor_outbox where advisor = '573103897969' and sent_at is null;
commit;
