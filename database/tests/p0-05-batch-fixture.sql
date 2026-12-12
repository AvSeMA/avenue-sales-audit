-- Synthetic local fixture from catalog only; no source rows or credentials.
CREATE TABLE public.field_sections(section_id integer PRIMARY KEY,source_name text NOT NULL);
CREATE TABLE public.field_registry(registry_id bigint PRIMARY KEY,section_id integer NOT NULL,source_field_number text,storage_table text,physical_columns jsonb,update_policy text,UNIQUE(section_id,registry_id));
CREATE TABLE public.record_identity_fields(section_id integer,registry_id bigint,PRIMARY KEY(section_id,registry_id));
CREATE TABLE public.ingestion_runs(run_id bigint PRIMARY KEY);
CREATE TABLE public.analysis_runs(analysis_run_id bigint PRIMARY KEY);
CREATE SEQUENCE public.source_records_record_id_seq;
CREATE SEQUENCE public.source_record_versions_version_id_seq;
INSERT INTO public.field_sections VALUES (1,'amoCRM'),(2,'amoCRM'),(3,'amoCRM'),(4,'amoCRM'),(5,'amoCRM'),(6,'amoCRM'),(7,'amoCRM'),(10,'amoCRM'),(11,'amoCRM'),(12,'amoCRM'),(13,'amoCRM'),(14,'amoCRM');
INSERT INTO public.field_registry VALUES
(1,1,'1','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_001_id_kontakta_amocrm"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(2,1,'2','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"display_name":"f_002_imya_kontakta","reference_id":"f_002_imya_kontakta_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(3,1,'3','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"display_name":"f_003_familiya_kontakta","reference_id":"f_003_familiya_kontakta_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(4,1,'4','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"display_name":"f_004_polnoe_nazvanie_kontakta","reference_id":"f_004_polnoe_nazvanie_kontakta_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(5,1,'5','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_005_vse_nomera_telefonov"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(6,1,'6','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"original":"f_006_tip_kazhdogo_nomera_telefona_original","normalized":"f_006_tip_kazhdogo_nomera_telefona_normalized"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(7,1,'7','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"original":"f_007_elektronnaya_pochta_original","normalized":"f_007_elektronnaya_pochta_normalized"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(8,1,'8','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_008_id_otvetstvennogo_menedzhera"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(9,1,'9','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_009_id_sozdatelya_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(10,1,'10','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"date":"f_010_data_i_vremya_sozdaniya_kontakta_date","timestamp":"f_010_data_i_vremya_sozdaniya_kontakta_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(11,1,'11','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_011_id_poslednego_redaktora"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(12,1,'12','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"date":"f_012_data_i_vremya_poslednego_izmeneniy_date","timestamp":"f_012_data_i_vremya_poslednego_izmeneniy_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(13,1,'13','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_013_id_gruppy_polzovateley"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(14,1,'14','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_014_id_svyazannyh_sdelok"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(15,1,'15','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_015_id_svyazannyh_kompaniy"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(16,1,'16','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_016_id_tegov_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(17,1,'17','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"display_name":"f_017_nazvaniya_tegov_kontakta","reference_id":"f_017_nazvaniya_tegov_kontakta_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(18,1,'18','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_018_id_polzovatelskih_poley"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(19,1,'19','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"display_name":"f_019_znacheniya_polzovatelskih_poley","reference_id":"f_019_znacheniya_polzovatelskih_poley_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(20,1,'20','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_020_priznak_udaleniya_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(21,1,'21','src_01_amocrm_1_kontakty_vsya_klientskaya_baza','{"value":"f_021_id_kontakta_posle_obedineniya_dubl"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(22,2,'22','src_02_amocrm_2_sdelki','{"value":"f_022_id_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(23,2,'23','src_02_amocrm_2_sdelki','{"display_name":"f_023_nazvanie_sdelki","reference_id":"f_023_nazvanie_sdelki_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(24,2,'24','src_02_amocrm_2_sdelki','{"value":"f_024_byudzhet_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(25,2,'25','src_02_amocrm_2_sdelki','{"value":"f_025_id_voronki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(26,2,'26','src_02_amocrm_2_sdelki','{"value":"f_026_id_tekushchego_etapa"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(27,2,'27','src_02_amocrm_2_sdelki','{"value":"f_027_id_otvetstvennogo_menedzhera"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(28,2,'28','src_02_amocrm_2_sdelki','{"value":"f_028_id_sozdatelya_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(29,2,'29','src_02_amocrm_2_sdelki','{"value":"f_029_id_poslednego_redaktora"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(30,2,'30','src_02_amocrm_2_sdelki','{"date":"f_030_data_i_vremya_sozdaniya_sdelki_date","timestamp":"f_030_data_i_vremya_sozdaniya_sdelki_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(31,2,'31','src_02_amocrm_2_sdelki','{"date":"f_031_data_i_vremya_izmeneniya_sdelki_date","timestamp":"f_031_data_i_vremya_izmeneniya_sdelki_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(32,2,'32','src_02_amocrm_2_sdelki','{"date":"f_032_data_i_vremya_zakrytiya_sdelki_date","timestamp":"f_032_data_i_vremya_zakrytiya_sdelki_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(33,2,'33','src_02_amocrm_2_sdelki','{"value":"f_033_id_prichiny_otkaza"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(34,2,'34','src_02_amocrm_2_sdelki','{"value":"f_034_id_osnovnogo_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(35,2,'35','src_02_amocrm_2_sdelki','{"value":"f_035_id_vseh_dopolnitelnyh_kontaktov"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(36,2,'36','src_02_amocrm_2_sdelki','{"value":"f_036_id_svyazannoy_kompanii"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(37,2,'37','src_02_amocrm_2_sdelki','{"value":"f_037_id_istochnika_obrashcheniya"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(38,2,'38','src_02_amocrm_2_sdelki','{"value":"f_038_id_tegov_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(39,2,'39','src_02_amocrm_2_sdelki','{"display_name":"f_039_nazvaniya_tegov_sdelki","reference_id":"f_039_nazvaniya_tegov_sdelki_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(40,2,'40','src_02_amocrm_2_sdelki','{"value":"f_040_priznak_udaleniya_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(41,2,'41','src_02_amocrm_2_sdelki','{"value":"f_041_id_gruppy_polzovateley"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(42,2,'42','src_02_amocrm_2_sdelki','{"display_name":"f_042_srok_blizhayshey_zadachi","reference_id":"f_042_srok_blizhayshey_zadachi_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(43,3,'43','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_043_napravlenie_uslug","reference_id":"f_043_napravlenie_uslug_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(44,3,'44','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_044_osnovnaya_usluga","reference_id":"f_044_osnovnaya_usluga_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(45,3,'45','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_045_dopolnitelnye_uslugi","reference_id":"f_045_dopolnitelnye_uslugi_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(46,3,'46','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_046_tip_pomeshcheniya","reference_id":"f_046_tip_pomeshcheniya_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(47,3,'47','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_047_ploshchad_pomeshcheniya","reference_id":"f_047_ploshchad_pomeshcheniya_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(48,3,'48','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_048_adres","reference_id":"f_048_adres_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(49,3,'49','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_049_gorod","reference_id":"f_049_gorod_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(50,3,'50','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_050_podezd","reference_id":"f_050_podezd_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(51,3,'51','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_051_etazh","reference_id":"f_051_etazh_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(52,3,'52','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_052_kvartira_ofis","reference_id":"f_052_kvartira_ofis_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(53,3,'53','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"date":"f_053_planiruemaya_data_uborki_date","timestamp":"f_053_planiruemaya_data_uborki_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(54,3,'54','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"date":"f_054_vremya_nachala_uborki_date","timestamp":"f_054_vremya_nachala_uborki_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(55,3,'55','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_055_klinery","reference_id":"f_055_klinery_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(56,3,'56','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_056_menedzher_obekta","reference_id":"f_056_menedzher_obekta_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(57,3,'57','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"value":"f_057_osnovnaya_summa"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(58,3,'58','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_058_kommentarii","reference_id":"f_058_kommentarii_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(59,3,'59','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_059_kommentariy_k_uborke","reference_id":"f_059_kommentariy_k_uborke_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(60,3,'60','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"value":"f_060_otsenka_kachestva"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(61,3,'61','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"value":"f_061_otsenka_servisa"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(62,3,'62','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_062_usluga_osnovnaya_alternativnoe_pol","reference_id":"f_062_usluga_osnovnaya_alternativnoe_pol_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(63,3,'63','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_063_dopolnitelnye_uslugi_alternativnoe","reference_id":"f_063_dopolnitelnye_uslugi_alternativnoe_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(64,3,'64','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_064_kommentarii_k_uslugam","reference_id":"f_064_kommentarii_k_uslugam_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(65,3,'65','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_065_otkuda_klient","reference_id":"f_065_otkuda_klient_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(66,3,'66','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_066_s_sayta","reference_id":"f_066_s_sayta_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(67,3,'67','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_067_obyavlenie","reference_id":"f_067_obyavlenie_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(68,3,'68','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_068_ssylka_na_obyavlenie_avito","reference_id":"f_068_ssylka_na_obyavlenie_avito_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(69,3,'69','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_069_kp","reference_id":"f_069_kp_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(70,3,'70','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_070_prioritet","reference_id":"f_070_prioritet_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(71,3,'71','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"original":"f_071_telefon_reaktivatsii_original","normalized":"f_071_telefon_reaktivatsii_normalized"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(72,3,'72','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_072_kanal_reaktivatsii","reference_id":"f_072_kanal_reaktivatsii_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(73,3,'73','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_073_tekst_reaktivatsii","reference_id":"f_073_tekst_reaktivatsii_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(74,3,'74','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_074_utm_source","reference_id":"f_074_utm_source_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(75,3,'75','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_075_utm_medium","reference_id":"f_075_utm_medium_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(76,3,'76','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_076_utm_campaign","reference_id":"f_076_utm_campaign_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(77,3,'77','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_077_utm_term","reference_id":"f_077_utm_term_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(78,3,'78','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_078_utm_content","reference_id":"f_078_utm_content_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(79,3,'79','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_079_roistat","reference_id":"f_079_roistat_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(80,3,'80','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_080_osobennosti_obekta","reference_id":"f_080_osobennosti_obekta_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(81,3,'81','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_081_sostav_soglasovannyh_rabot","reference_id":"f_081_sostav_soglasovannyh_rabot_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(82,3,'82','src_03_amocrm_3_polzovatelskie_polya_kartochki_sd','{"display_name":"f_082_dopolnitelnye_dogovorennosti","reference_id":"f_082_dopolnitelnye_dogovorennosti_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(83,4,'83','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_083_id_sobytiya_izmeneniya_sdelki"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(84,4,'84','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_084_id_sdelki"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(85,4,'85','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"date":"f_085_data_i_vremya_izmeneniya_date","timestamp":"f_085_data_i_vremya_izmeneniya_at"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(86,4,'86','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_086_id_sotrudnika_sovershivshego_izmen"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(87,4,'87','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_087_predydushchiy_etap","reference_id":"f_087_predydushchiy_etap_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(88,4,'88','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_088_novyy_etap","reference_id":"f_088_novyy_etap_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(89,4,'89','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_089_predydushchiy_otvetstvennyy","reference_id":"f_089_predydushchiy_otvetstvennyy_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(90,4,'90','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_090_novyy_otvetstvennyy","reference_id":"f_090_novyy_otvetstvennyy_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(91,4,'91','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_091_predydushchiy_byudzhet"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(92,4,'92','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_092_novyy_byudzhet"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(93,4,'93','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_093_predydushchee_nazvanie_sdelki","reference_id":"f_093_predydushchee_nazvanie_sdelki_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(94,4,'94','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_094_novoe_nazvanie_sdelki","reference_id":"f_094_novoe_nazvanie_sdelki_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(95,4,'95','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_095_id_izmenennogo_polzovatelskogo_pol"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(96,4,'96','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_096_predydushchee_znachenie_polya","reference_id":"f_096_predydushchee_znachenie_polya_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(97,4,'97','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_097_novoe_znachenie_polya","reference_id":"f_097_novoe_znachenie_polya_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(98,4,'98','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_098_predydushchaya_voronka","reference_id":"f_098_predydushchaya_voronka_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(99,4,'99','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_099_novaya_voronka","reference_id":"f_099_novaya_voronka_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(100,4,'100','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_100_dobavlennyy_teg","reference_id":"f_100_dobavlennyy_teg_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(101,4,'101','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_101_udalennyy_teg","reference_id":"f_101_udalennyy_teg_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(102,4,'102','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_102_privyazannyy_kontakt","reference_id":"f_102_privyazannyy_kontakt_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(103,4,'103','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_103_otvyazannyy_kontakt","reference_id":"f_103_otvyazannyy_kontakt_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(104,4,'104','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_104_sobytie_sozdaniya_sdelki","reference_id":"f_104_sobytie_sozdaniya_sdelki_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(105,4,'105','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_105_sobytie_udaleniya_sdelki"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(106,4,'106','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"value":"f_106_sobytie_vosstanovleniya_sdelki"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(107,4,'107','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_107_sobytie_obedineniya_sdelok","reference_id":"f_107_sobytie_obedineniya_sdelok_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(108,4,'108','src_04_amocrm_4_istoriya_izmeneniy_sdelok','{"display_name":"f_108_izmenenie_prichiny_otkaza","reference_id":"f_108_izmenenie_prichiny_otkaza_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(109,5,'109','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"value":"f_109_id_sobytiya"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(110,5,'110','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"value":"f_110_id_kontakta"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(111,5,'111','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"date":"f_111_data_i_vremya_sobytiya_date","timestamp":"f_111_data_i_vremya_sobytiya_at"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(112,5,'112','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"value":"f_112_id_avtora_izmeneniya"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(113,5,'113','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_113_sobytie_sozdaniya_kontakta","reference_id":"f_113_sobytie_sozdaniya_kontakta_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(114,5,'114','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_114_predydushchee_imya_kontakta","reference_id":"f_114_predydushchee_imya_kontakta_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(115,5,'115','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_115_novoe_imya_kontakta","reference_id":"f_115_novoe_imya_kontakta_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(116,5,'116','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"original":"f_116_predydushchiy_telefon_original","normalized":"f_116_predydushchiy_telefon_normalized"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(117,5,'117','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"original":"f_117_novyy_telefon_original","normalized":"f_117_novyy_telefon_normalized"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(118,5,'118','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_118_predydushchiy_otvetstvennyy","reference_id":"f_118_predydushchiy_otvetstvennyy_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(119,5,'119','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_119_novyy_otvetstvennyy","reference_id":"f_119_novyy_otvetstvennyy_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(120,5,'120','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"value":"f_120_id_izmenennogo_polya"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(121,5,'121','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_121_predydushchee_znachenie_polya","reference_id":"f_121_predydushchee_znachenie_polya_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(122,5,'122','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_122_novoe_znachenie_polya","reference_id":"f_122_novoe_znachenie_polya_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(123,5,'123','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_123_dobavlennyy_teg","reference_id":"f_123_dobavlennyy_teg_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(124,5,'124','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_124_udalennyy_teg","reference_id":"f_124_udalennyy_teg_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(125,5,'125','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_125_privyazannaya_sdelka","reference_id":"f_125_privyazannaya_sdelka_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(126,5,'126','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_126_otvyazannaya_sdelka","reference_id":"f_126_otvyazannaya_sdelka_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(127,5,'127','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"display_name":"f_127_sobytie_obedineniya_kontaktov","reference_id":"f_127_sobytie_obedineniya_kontaktov_id"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(128,5,'128','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"value":"f_128_sobytie_udaleniya_kontakta"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(129,5,'129','src_05_amocrm_5_istoriya_izmeneniy_kontaktov','{"value":"f_129_sobytie_vosstanovleniya_kontakta"}'::jsonb,'A2: добавлять события, дедупликация по ID; историю не перезаписывать'),
(130,6,'130','src_06_amocrm_6_primechaniya','{"value":"f_130_id_primechaniya"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(131,6,'131','src_06_amocrm_6_primechaniya','{"display_name":"f_131_tip_primechaniya","reference_id":"f_131_tip_primechaniya_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(132,6,'132','src_06_amocrm_6_primechaniya','{"display_name":"f_132_tekst_primechaniya","reference_id":"f_132_tekst_primechaniya_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(133,6,'133','src_06_amocrm_6_primechaniya','{"value":"f_133_id_avtora_primechaniya"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(134,6,'134','src_06_amocrm_6_primechaniya','{"value":"f_134_id_poslednego_redaktora"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(135,6,'135','src_06_amocrm_6_primechaniya','{"date":"f_135_data_i_vremya_sozdaniya_date","timestamp":"f_135_data_i_vremya_sozdaniya_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(136,6,'136','src_06_amocrm_6_primechaniya','{"date":"f_136_data_i_vremya_redaktirovaniya_date","timestamp":"f_136_data_i_vremya_redaktirovaniya_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(137,6,'137','src_06_amocrm_6_primechaniya','{"display_name":"f_137_tip_svyazannoy_sushchnosti","reference_id":"f_137_tip_svyazannoy_sushchnosti_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(138,6,'138','src_06_amocrm_6_primechaniya','{"value":"f_138_id_svyazannogo_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(139,6,'139','src_06_amocrm_6_primechaniya','{"value":"f_139_id_svyazannoy_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(140,6,'140','src_06_amocrm_6_primechaniya','{"value":"f_140_id_otvetstvennogo_polzovatelya"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(141,6,'141','src_06_amocrm_6_primechaniya','{"display_name":"f_141_istochnik_sozdaniya_primechaniya","reference_id":"f_141_istochnik_sozdaniya_primechaniya_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(142,6,'142','src_06_amocrm_6_primechaniya','{"display_name":"f_142_ssylka_na_vlozhenie","reference_id":"f_142_ssylka_na_vlozhenie_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(143,6,'143','src_06_amocrm_6_primechaniya','{"display_name":"f_143_nazvanie_vlozheniya","reference_id":"f_143_nazvanie_vlozheniya_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(144,6,'144','src_06_amocrm_6_primechaniya','{"value":"f_144_id_vlozheniya"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(145,6,'145','src_06_amocrm_6_primechaniya','{"value":"f_145_sobytie_udaleniya_primechaniya"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(146,6,'146','src_06_amocrm_6_primechaniya','{"display_name":"f_146_predydushchaya_versiya_teksta_prim","reference_id":"f_146_predydushchaya_versiya_teksta_prim_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(147,7,'147','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"value":"f_147_id_primechaniya_zvonka"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(148,7,'148','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"value":"f_148_uuid_zvonka_telefonii"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(149,7,'149','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"display_name":"f_149_napravlenie_zvonka","reference_id":"f_149_napravlenie_zvonka_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(150,7,'150','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"date":"f_150_data_i_vremya_zvonka_date","timestamp":"f_150_data_i_vremya_zvonka_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(151,7,'151','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"original":"f_151_nomer_telefona_klienta_original","normalized":"f_151_nomer_telefona_klienta_normalized"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(152,7,'152','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"original":"f_152_nomer_telefona_sotrudnika_original","normalized":"f_152_nomer_telefona_sotrudnika_normalized"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(153,7,'153','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"value":"f_153_dlitelnost_zvonka"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(154,7,'154','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"display_name":"f_154_status_zvonka","reference_id":"f_154_status_zvonka_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(155,7,'155','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"display_name":"f_155_rezultat_zvonka","reference_id":"f_155_rezultat_zvonka_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(156,7,'156','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"value":"f_156_id_sotrudnika"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(157,7,'157','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"value":"f_157_id_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(158,7,'158','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"value":"f_158_id_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(159,7,'159','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"display_name":"f_159_ssylka_na_audiozapis","reference_id":"f_159_ssylka_na_audiozapis_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(160,7,'160','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"original":"f_160_nazvanie_istochnika_telefonii_original","normalized":"f_160_nazvanie_istochnika_telefonii_normalized"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(161,7,'161','src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr','{"value":"f_161_id_sobytiya_zvonka"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(201,10,'201','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_201_id_besedy_talk_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(202,10,'202','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_202_id_chata_chat_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(203,10,'203','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_203_id_svyazannogo_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(204,10,'204','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_204_id_svyazannoy_sdelki"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(205,10,'205','src_10_amocrm_10_besedy_i_chaty_amocrm','{"display_name":"f_205_tip_svyazannoy_sushchnosti","reference_id":"f_205_tip_svyazannoy_sushchnosti_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(206,10,'206','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_206_id_svyazannoy_sushchnosti"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(207,10,'207','src_10_amocrm_10_besedy_i_chaty_amocrm','{"date":"f_207_data_i_vremya_sozdaniya_besedy_date","timestamp":"f_207_data_i_vremya_sozdaniya_besedy_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(208,10,'208','src_10_amocrm_10_besedy_i_chaty_amocrm','{"date":"f_208_data_i_vremya_zakrytiya_besedy_date","timestamp":"f_208_data_i_vremya_zakrytiya_besedy_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(209,10,'209','src_10_amocrm_10_besedy_i_chaty_amocrm','{"display_name":"f_209_status_besedy","reference_id":"f_209_status_besedy_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(210,10,'210','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_210_id_otvetstvennogo_sotrudnika"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(211,10,'211','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_211_id_istochnika_perepiski"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(212,10,'212','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_212_id_kanala_perepiski"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(213,10,'213','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_213_id_soobshcheniya"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(214,10,'214','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_214_id_sobytiya_vhodyashchego_soobshch"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(215,10,'215','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_215_id_sobytiya_ishodyashchego_soobshc"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(216,10,'216','src_10_amocrm_10_besedy_i_chaty_amocrm','{"date":"f_216_data_i_vremya_soobshcheniya_date","timestamp":"f_216_data_i_vremya_soobshcheniya_at"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(217,10,'217','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_217_id_fakticheskogo_avtora_soobshchen"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(218,10,'218','src_10_amocrm_10_besedy_i_chaty_amocrm','{"display_name":"f_218_napravlenie_soobshcheniya","reference_id":"f_218_napravlenie_soobshcheniya_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(219,10,'219','src_10_amocrm_10_besedy_i_chaty_amocrm','{"display_name":"f_219_sobytie_sozdaniya_besedy","reference_id":"f_219_sobytie_sozdaniya_besedy_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(220,10,'220','src_10_amocrm_10_besedy_i_chaty_amocrm','{"display_name":"f_220_sobytie_zakrytiya_besedy","reference_id":"f_220_sobytie_zakrytiya_besedy_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(221,10,'221','src_10_amocrm_10_besedy_i_chaty_amocrm','{"display_name":"f_221_sobytie_povtornogo_otkrytiya_besed","reference_id":"f_221_sobytie_povtornogo_otkrytiya_besed_id"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(222,10,'222','src_10_amocrm_10_besedy_i_chaty_amocrm','{"value":"f_222_svyaz_id_chata_s_id_kontakta"}'::jsonb,'A1: идемпотентный upsert по ID; инкрементально, периодическая сверка'),
(223,11,'223','src_11_amocrm_11_spravochnik_sotrudnikov','{"value":"f_223_id_polzovatelya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(224,11,'224','src_11_amocrm_11_spravochnik_sotrudnikov','{"display_name":"f_224_imya_i_familiya_polzovatelya","reference_id":"f_224_imya_i_familiya_polzovatelya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(225,11,'225','src_11_amocrm_11_spravochnik_sotrudnikov','{"value":"f_225_priznak_aktivnogo_polzovatelya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(226,11,'226','src_11_amocrm_11_spravochnik_sotrudnikov','{"value":"f_226_id_gruppy_polzovatelya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(227,11,'227','src_11_amocrm_11_spravochnik_sotrudnikov','{"display_name":"f_227_nazvanie_gruppy_polzovatelya","reference_id":"f_227_nazvanie_gruppy_polzovatelya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(228,11,'228','src_11_amocrm_11_spravochnik_sotrudnikov','{"value":"f_228_id_roli_polzovatelya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(229,11,'229','src_11_amocrm_11_spravochnik_sotrudnikov','{"display_name":"f_229_nazvanie_roli_polzovatelya","reference_id":"f_229_nazvanie_roli_polzovatelya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(230,12,'230','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"value":"f_230_id_voronki_fiz_otdel"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(231,12,'231','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"display_name":"f_231_nazvanie_voronki","reference_id":"f_231_nazvanie_voronki_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(232,12,'232','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"value":"f_232_id_etapa"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(233,12,'233','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"display_name":"f_233_nazvanie_etapa","reference_id":"f_233_nazvanie_etapa_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(234,12,'234','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"value":"f_234_poryadkovyy_nomer_etapa"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(235,12,'235','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"display_name":"f_235_tip_etapa","reference_id":"f_235_tip_etapa_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(236,12,'236','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"value":"f_236_priznak_sistemnogo_etapa"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(237,12,'237','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"value":"f_237_priznak_vozmozhnosti_redaktirovani"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(238,12,'238','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"display_name":"f_238_tsvet_etapa","reference_id":"f_238_tsvet_etapa_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(239,12,'239','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"value":"f_239_id_prichiny_otkaza"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(240,12,'240','src_12_amocrm_12_spravochnik_voronki_i_etapov','{"display_name":"f_240_nazvanie_prichiny_otkaza","reference_id":"f_240_nazvanie_prichiny_otkaza_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(241,13,'241','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_241_id_polya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(242,13,'242','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"display_name":"f_242_nazvanie_polya","reference_id":"f_242_nazvanie_polya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(243,13,'243','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"display_name":"f_243_kod_polya","reference_id":"f_243_kod_polya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(244,13,'244','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"display_name":"f_244_tip_polya","reference_id":"f_244_tip_polya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(245,13,'245','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"display_name":"f_245_tip_sushchnosti_polya","reference_id":"f_245_tip_sushchnosti_polya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(246,13,'246','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_246_id_gruppy_poley"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(247,13,'247','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"display_name":"f_247_nazvanie_gruppy_poley","reference_id":"f_247_nazvanie_gruppy_poley_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(248,13,'248','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"display_name":"f_248_poryadok_otobrazheniya_polya","reference_id":"f_248_poryadok_otobrazheniya_polya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(249,13,'249','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_249_id_dopustimogo_znacheniya_polya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(250,13,'250','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"display_name":"f_250_nazvanie_dopustimogo_znacheniya","reference_id":"f_250_nazvanie_dopustimogo_znacheniya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(251,13,'251','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_251_priznak_sistemnogo_polya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(252,13,'252','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_252_priznak_obyazatelnosti_polya_v_crm"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(253,13,'253','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_253_id_etapov_na_kotoryh_pole_obyazate"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(254,13,'254','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_254_priznak_dostupnosti_redaktirovaniy"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(255,13,'255','src_13_amocrm_13_spravochnik_polzovatelskih_poley','{"value":"f_255_priznak_mnozhestvennogo_znacheniya"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(256,14,'256','src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt','{"value":"f_256_id_tipa_zadachi"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(257,14,'257','src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt','{"display_name":"f_257_nazvanie_tipa_zadachi","reference_id":"f_257_nazvanie_tipa_zadachi_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(258,14,'258','src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt','{"value":"f_258_id_ili_sistemnyy_klyuch_tipa_sobyt"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(259,14,'259','src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt','{"display_name":"f_259_nazvanie_tipa_sobytiya","reference_id":"f_259_nazvanie_tipa_sobytiya_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений'),
(260,14,'260','src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt','{"display_name":"f_260_tip_sushchnosti_k_kotoroy_otnosits","reference_id":"f_260_tip_sushchnosti_k_kotoroy_otnosits_id"}'::jsonb,'A3: полная синхронизация при старте, далее ежедневно и после изменений');
INSERT INTO public.record_identity_fields VALUES (1,1),(2,22),(4,83),(5,109),(6,130),(7,147),(10,201),(10,202),(10,213),(11,223),(12,230),(12,232),(12,239),(13,241),(14,256),(14,258);
CREATE TABLE public."source_records" (
 "record_id" bigint DEFAULT nextval('source_records_record_id_seq'::regclass) NOT NULL,
 "section_id" integer NOT NULL,
 "record_kind" text NOT NULL,
 "record_key" text NOT NULL,
 "identity_origin" text NOT NULL,
 "external_record_id" text,
 "key_registry_id" bigint,
 "update_policy" text NOT NULL,
 "analysis_run_id" bigint,
 "raw_payload" jsonb DEFAULT '{}'::jsonb NOT NULL,
 "source_created_at" timestamp with time zone,
 "source_updated_at" timestamp with time zone,
 "source_timezone" text,
 "timezone_resolution" text,
 "ingested_at" timestamp with time zone DEFAULT now() NOT NULL,
 "ingestion_run_id" bigint,
 "is_deleted" boolean
);
CREATE TABLE public."source_record_versions" (
 "version_id" bigint DEFAULT nextval('source_record_versions_version_id_seq'::regclass) NOT NULL,
 "record_id" bigint NOT NULL,
 "version_no" integer NOT NULL,
 "captured_at" timestamp with time zone DEFAULT now() NOT NULL,
 "source_updated_at" timestamp with time zone,
 "content_hash" text NOT NULL,
 "raw_payload" jsonb NOT NULL,
 "normalized_snapshot" jsonb DEFAULT '{}'::jsonb NOT NULL
);
CREATE TABLE public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 1 NOT NULL,
 "f_001_id_kontakta_amocrm" text,
 "f_002_imya_kontakta" text,
 "f_002_imya_kontakta_id" text,
 "f_003_familiya_kontakta" text,
 "f_003_familiya_kontakta_id" text,
 "f_004_polnoe_nazvanie_kontakta" text,
 "f_004_polnoe_nazvanie_kontakta_id" text,
 "f_005_vse_nomera_telefonov" jsonb,
 "f_006_tip_kazhdogo_nomera_telefona_original" text,
 "f_006_tip_kazhdogo_nomera_telefona_normalized" text,
 "f_007_elektronnaya_pochta_original" text,
 "f_007_elektronnaya_pochta_normalized" text,
 "f_008_id_otvetstvennogo_menedzhera" text,
 "f_009_id_sozdatelya_kontakta" text,
 "f_010_data_i_vremya_sozdaniya_kontakta_at" timestamp with time zone,
 "f_010_data_i_vremya_sozdaniya_kontakta_date" date,
 "f_011_id_poslednego_redaktora" text,
 "f_012_data_i_vremya_poslednego_izmeneniy_at" timestamp with time zone,
 "f_012_data_i_vremya_poslednego_izmeneniy_date" date,
 "f_013_id_gruppy_polzovateley" text,
 "f_014_id_svyazannyh_sdelok" text,
 "f_015_id_svyazannyh_kompaniy" text,
 "f_016_id_tegov_kontakta" text,
 "f_017_nazvaniya_tegov_kontakta" text,
 "f_017_nazvaniya_tegov_kontakta_id" text,
 "f_018_id_polzovatelskih_poley" text,
 "f_019_znacheniya_polzovatelskih_poley" text,
 "f_019_znacheniya_polzovatelskih_poley_id" text,
 "f_020_priznak_udaleniya_kontakta" boolean,
 "f_021_id_kontakta_posle_obedineniya_dubl" text
);
CREATE TABLE public."src_02_amocrm_2_sdelki" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 2 NOT NULL,
 "f_022_id_sdelki" text,
 "f_023_nazvanie_sdelki" text,
 "f_023_nazvanie_sdelki_id" text,
 "f_024_byudzhet_sdelki" numeric(14,2),
 "f_025_id_voronki" text,
 "f_026_id_tekushchego_etapa" text,
 "f_027_id_otvetstvennogo_menedzhera" text,
 "f_028_id_sozdatelya_sdelki" text,
 "f_029_id_poslednego_redaktora" text,
 "f_030_data_i_vremya_sozdaniya_sdelki_at" timestamp with time zone,
 "f_030_data_i_vremya_sozdaniya_sdelki_date" date,
 "f_031_data_i_vremya_izmeneniya_sdelki_at" timestamp with time zone,
 "f_031_data_i_vremya_izmeneniya_sdelki_date" date,
 "f_032_data_i_vremya_zakrytiya_sdelki_at" timestamp with time zone,
 "f_032_data_i_vremya_zakrytiya_sdelki_date" date,
 "f_033_id_prichiny_otkaza" text,
 "f_034_id_osnovnogo_kontakta" text,
 "f_035_id_vseh_dopolnitelnyh_kontaktov" text,
 "f_036_id_svyazannoy_kompanii" text,
 "f_037_id_istochnika_obrashcheniya" text,
 "f_038_id_tegov_sdelki" text,
 "f_039_nazvaniya_tegov_sdelki" text,
 "f_039_nazvaniya_tegov_sdelki_id" text,
 "f_040_priznak_udaleniya_sdelki" boolean,
 "f_041_id_gruppy_polzovateley" text,
 "f_042_srok_blizhayshey_zadachi" text,
 "f_042_srok_blizhayshey_zadachi_id" text
);
CREATE TABLE public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 3 NOT NULL,
 "f_043_napravlenie_uslug" text,
 "f_043_napravlenie_uslug_id" text,
 "f_044_osnovnaya_usluga" text,
 "f_044_osnovnaya_usluga_id" text,
 "f_045_dopolnitelnye_uslugi" text,
 "f_045_dopolnitelnye_uslugi_id" text,
 "f_046_tip_pomeshcheniya" text,
 "f_046_tip_pomeshcheniya_id" text,
 "f_047_ploshchad_pomeshcheniya" text,
 "f_047_ploshchad_pomeshcheniya_id" text,
 "f_048_adres" text,
 "f_048_adres_id" text,
 "f_049_gorod" text,
 "f_049_gorod_id" text,
 "f_050_podezd" text,
 "f_050_podezd_id" text,
 "f_051_etazh" text,
 "f_051_etazh_id" text,
 "f_052_kvartira_ofis" text,
 "f_052_kvartira_ofis_id" text,
 "f_053_planiruemaya_data_uborki_at" timestamp with time zone,
 "f_053_planiruemaya_data_uborki_date" date,
 "f_054_vremya_nachala_uborki_at" timestamp with time zone,
 "f_054_vremya_nachala_uborki_date" date,
 "f_055_klinery" text,
 "f_055_klinery_id" text,
 "f_056_menedzher_obekta" text,
 "f_056_menedzher_obekta_id" text,
 "f_057_osnovnaya_summa" numeric(14,2),
 "f_058_kommentarii" text,
 "f_058_kommentarii_id" text,
 "f_059_kommentariy_k_uborke" text,
 "f_059_kommentariy_k_uborke_id" text,
 "f_060_otsenka_kachestva" numeric,
 "f_061_otsenka_servisa" numeric,
 "f_062_usluga_osnovnaya_alternativnoe_pol" text,
 "f_062_usluga_osnovnaya_alternativnoe_pol_id" text,
 "f_063_dopolnitelnye_uslugi_alternativnoe" text,
 "f_063_dopolnitelnye_uslugi_alternativnoe_id" text,
 "f_064_kommentarii_k_uslugam" text,
 "f_064_kommentarii_k_uslugam_id" text,
 "f_065_otkuda_klient" text,
 "f_065_otkuda_klient_id" text,
 "f_066_s_sayta" text,
 "f_066_s_sayta_id" text,
 "f_067_obyavlenie" text,
 "f_067_obyavlenie_id" text,
 "f_068_ssylka_na_obyavlenie_avito" text,
 "f_068_ssylka_na_obyavlenie_avito_id" text,
 "f_069_kp" text,
 "f_069_kp_id" text,
 "f_070_prioritet" text,
 "f_070_prioritet_id" text,
 "f_071_telefon_reaktivatsii_original" text,
 "f_071_telefon_reaktivatsii_normalized" text,
 "f_072_kanal_reaktivatsii" text,
 "f_072_kanal_reaktivatsii_id" text,
 "f_073_tekst_reaktivatsii" text,
 "f_073_tekst_reaktivatsii_id" text,
 "f_074_utm_source" text,
 "f_074_utm_source_id" text,
 "f_075_utm_medium" text,
 "f_075_utm_medium_id" text,
 "f_076_utm_campaign" text,
 "f_076_utm_campaign_id" text,
 "f_077_utm_term" text,
 "f_077_utm_term_id" text,
 "f_078_utm_content" text,
 "f_078_utm_content_id" text,
 "f_079_roistat" text,
 "f_079_roistat_id" text,
 "f_080_osobennosti_obekta" text,
 "f_080_osobennosti_obekta_id" text,
 "f_081_sostav_soglasovannyh_rabot" text,
 "f_081_sostav_soglasovannyh_rabot_id" text,
 "f_082_dopolnitelnye_dogovorennosti" text,
 "f_082_dopolnitelnye_dogovorennosti_id" text
);
CREATE TABLE public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 4 NOT NULL,
 "f_083_id_sobytiya_izmeneniya_sdelki" text,
 "f_084_id_sdelki" text,
 "f_085_data_i_vremya_izmeneniya_at" timestamp with time zone,
 "f_085_data_i_vremya_izmeneniya_date" date,
 "f_086_id_sotrudnika_sovershivshego_izmen" text,
 "f_087_predydushchiy_etap" text,
 "f_087_predydushchiy_etap_id" text,
 "f_088_novyy_etap" text,
 "f_088_novyy_etap_id" text,
 "f_089_predydushchiy_otvetstvennyy" text,
 "f_089_predydushchiy_otvetstvennyy_id" text,
 "f_090_novyy_otvetstvennyy" text,
 "f_090_novyy_otvetstvennyy_id" text,
 "f_091_predydushchiy_byudzhet" numeric(14,2),
 "f_092_novyy_byudzhet" numeric(14,2),
 "f_093_predydushchee_nazvanie_sdelki" text,
 "f_093_predydushchee_nazvanie_sdelki_id" text,
 "f_094_novoe_nazvanie_sdelki" text,
 "f_094_novoe_nazvanie_sdelki_id" text,
 "f_095_id_izmenennogo_polzovatelskogo_pol" text,
 "f_096_predydushchee_znachenie_polya" text,
 "f_096_predydushchee_znachenie_polya_id" text,
 "f_097_novoe_znachenie_polya" text,
 "f_097_novoe_znachenie_polya_id" text,
 "f_098_predydushchaya_voronka" text,
 "f_098_predydushchaya_voronka_id" text,
 "f_099_novaya_voronka" text,
 "f_099_novaya_voronka_id" text,
 "f_100_dobavlennyy_teg" text,
 "f_100_dobavlennyy_teg_id" text,
 "f_101_udalennyy_teg" text,
 "f_101_udalennyy_teg_id" text,
 "f_102_privyazannyy_kontakt" text,
 "f_102_privyazannyy_kontakt_id" text,
 "f_103_otvyazannyy_kontakt" text,
 "f_103_otvyazannyy_kontakt_id" text,
 "f_104_sobytie_sozdaniya_sdelki" text,
 "f_104_sobytie_sozdaniya_sdelki_id" text,
 "f_105_sobytie_udaleniya_sdelki" boolean,
 "f_106_sobytie_vosstanovleniya_sdelki" boolean,
 "f_107_sobytie_obedineniya_sdelok" text,
 "f_107_sobytie_obedineniya_sdelok_id" text,
 "f_108_izmenenie_prichiny_otkaza" text,
 "f_108_izmenenie_prichiny_otkaza_id" text
);
CREATE TABLE public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 5 NOT NULL,
 "f_109_id_sobytiya" text,
 "f_110_id_kontakta" text,
 "f_111_data_i_vremya_sobytiya_at" timestamp with time zone,
 "f_111_data_i_vremya_sobytiya_date" date,
 "f_112_id_avtora_izmeneniya" text,
 "f_113_sobytie_sozdaniya_kontakta" text,
 "f_113_sobytie_sozdaniya_kontakta_id" text,
 "f_114_predydushchee_imya_kontakta" text,
 "f_114_predydushchee_imya_kontakta_id" text,
 "f_115_novoe_imya_kontakta" text,
 "f_115_novoe_imya_kontakta_id" text,
 "f_116_predydushchiy_telefon_original" text,
 "f_116_predydushchiy_telefon_normalized" text,
 "f_117_novyy_telefon_original" text,
 "f_117_novyy_telefon_normalized" text,
 "f_118_predydushchiy_otvetstvennyy" text,
 "f_118_predydushchiy_otvetstvennyy_id" text,
 "f_119_novyy_otvetstvennyy" text,
 "f_119_novyy_otvetstvennyy_id" text,
 "f_120_id_izmenennogo_polya" text,
 "f_121_predydushchee_znachenie_polya" text,
 "f_121_predydushchee_znachenie_polya_id" text,
 "f_122_novoe_znachenie_polya" text,
 "f_122_novoe_znachenie_polya_id" text,
 "f_123_dobavlennyy_teg" text,
 "f_123_dobavlennyy_teg_id" text,
 "f_124_udalennyy_teg" text,
 "f_124_udalennyy_teg_id" text,
 "f_125_privyazannaya_sdelka" text,
 "f_125_privyazannaya_sdelka_id" text,
 "f_126_otvyazannaya_sdelka" text,
 "f_126_otvyazannaya_sdelka_id" text,
 "f_127_sobytie_obedineniya_kontaktov" text,
 "f_127_sobytie_obedineniya_kontaktov_id" text,
 "f_128_sobytie_udaleniya_kontakta" boolean,
 "f_129_sobytie_vosstanovleniya_kontakta" boolean
);
CREATE TABLE public."src_06_amocrm_6_primechaniya" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 6 NOT NULL,
 "f_130_id_primechaniya" text,
 "f_131_tip_primechaniya" text,
 "f_131_tip_primechaniya_id" text,
 "f_132_tekst_primechaniya" text,
 "f_132_tekst_primechaniya_id" text,
 "f_133_id_avtora_primechaniya" text,
 "f_134_id_poslednego_redaktora" text,
 "f_135_data_i_vremya_sozdaniya_at" timestamp with time zone,
 "f_135_data_i_vremya_sozdaniya_date" date,
 "f_136_data_i_vremya_redaktirovaniya_at" timestamp with time zone,
 "f_136_data_i_vremya_redaktirovaniya_date" date,
 "f_137_tip_svyazannoy_sushchnosti" text,
 "f_137_tip_svyazannoy_sushchnosti_id" text,
 "f_138_id_svyazannogo_kontakta" text,
 "f_139_id_svyazannoy_sdelki" text,
 "f_140_id_otvetstvennogo_polzovatelya" text,
 "f_141_istochnik_sozdaniya_primechaniya" text,
 "f_141_istochnik_sozdaniya_primechaniya_id" text,
 "f_142_ssylka_na_vlozhenie" text,
 "f_142_ssylka_na_vlozhenie_id" text,
 "f_143_nazvanie_vlozheniya" text,
 "f_143_nazvanie_vlozheniya_id" text,
 "f_144_id_vlozheniya" text,
 "f_145_sobytie_udaleniya_primechaniya" boolean,
 "f_146_predydushchaya_versiya_teksta_prim" text,
 "f_146_predydushchaya_versiya_teksta_prim_id" text
);
CREATE TABLE public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 7 NOT NULL,
 "f_147_id_primechaniya_zvonka" text,
 "f_148_uuid_zvonka_telefonii" text,
 "f_149_napravlenie_zvonka" text,
 "f_149_napravlenie_zvonka_id" text,
 "f_150_data_i_vremya_zvonka_at" timestamp with time zone,
 "f_150_data_i_vremya_zvonka_date" date,
 "f_151_nomer_telefona_klienta_original" text,
 "f_151_nomer_telefona_klienta_normalized" text,
 "f_152_nomer_telefona_sotrudnika_original" text,
 "f_152_nomer_telefona_sotrudnika_normalized" text,
 "f_153_dlitelnost_zvonka" bigint,
 "f_154_status_zvonka" text,
 "f_154_status_zvonka_id" text,
 "f_155_rezultat_zvonka" text,
 "f_155_rezultat_zvonka_id" text,
 "f_156_id_sotrudnika" text,
 "f_157_id_kontakta" text,
 "f_158_id_sdelki" text,
 "f_159_ssylka_na_audiozapis" text,
 "f_159_ssylka_na_audiozapis_id" text,
 "f_160_nazvanie_istochnika_telefonii_original" text,
 "f_160_nazvanie_istochnika_telefonii_normalized" text,
 "f_161_id_sobytiya_zvonka" text
);
CREATE TABLE public."src_10_amocrm_10_besedy_i_chaty_amocrm" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 10 NOT NULL,
 "f_201_id_besedy_talk_id" text,
 "f_202_id_chata_chat_id" text,
 "f_203_id_svyazannogo_kontakta" text,
 "f_204_id_svyazannoy_sdelki" text,
 "f_205_tip_svyazannoy_sushchnosti" text,
 "f_205_tip_svyazannoy_sushchnosti_id" text,
 "f_206_id_svyazannoy_sushchnosti" text,
 "f_207_data_i_vremya_sozdaniya_besedy_at" timestamp with time zone,
 "f_207_data_i_vremya_sozdaniya_besedy_date" date,
 "f_208_data_i_vremya_zakrytiya_besedy_at" timestamp with time zone,
 "f_208_data_i_vremya_zakrytiya_besedy_date" date,
 "f_209_status_besedy" text,
 "f_209_status_besedy_id" text,
 "f_210_id_otvetstvennogo_sotrudnika" text,
 "f_211_id_istochnika_perepiski" text,
 "f_212_id_kanala_perepiski" text,
 "f_213_id_soobshcheniya" text,
 "f_214_id_sobytiya_vhodyashchego_soobshch" text,
 "f_215_id_sobytiya_ishodyashchego_soobshc" text,
 "f_216_data_i_vremya_soobshcheniya_at" timestamp with time zone,
 "f_216_data_i_vremya_soobshcheniya_date" date,
 "f_217_id_fakticheskogo_avtora_soobshchen" text,
 "f_218_napravlenie_soobshcheniya" text,
 "f_218_napravlenie_soobshcheniya_id" text,
 "f_219_sobytie_sozdaniya_besedy" text,
 "f_219_sobytie_sozdaniya_besedy_id" text,
 "f_220_sobytie_zakrytiya_besedy" text,
 "f_220_sobytie_zakrytiya_besedy_id" text,
 "f_221_sobytie_povtornogo_otkrytiya_besed" text,
 "f_221_sobytie_povtornogo_otkrytiya_besed_id" text,
 "f_222_svyaz_id_chata_s_id_kontakta" text
);
CREATE TABLE public."src_11_amocrm_11_spravochnik_sotrudnikov" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 11 NOT NULL,
 "f_223_id_polzovatelya" text,
 "f_224_imya_i_familiya_polzovatelya" text,
 "f_224_imya_i_familiya_polzovatelya_id" text,
 "f_225_priznak_aktivnogo_polzovatelya" boolean,
 "f_226_id_gruppy_polzovatelya" text,
 "f_227_nazvanie_gruppy_polzovatelya" text,
 "f_227_nazvanie_gruppy_polzovatelya_id" text,
 "f_228_id_roli_polzovatelya" text,
 "f_229_nazvanie_roli_polzovatelya" text,
 "f_229_nazvanie_roli_polzovatelya_id" text
);
CREATE TABLE public."src_12_amocrm_12_spravochnik_voronki_i_etapov" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 12 NOT NULL,
 "f_230_id_voronki_fiz_otdel" text,
 "f_231_nazvanie_voronki" text,
 "f_231_nazvanie_voronki_id" text,
 "f_232_id_etapa" text,
 "f_233_nazvanie_etapa" text,
 "f_233_nazvanie_etapa_id" text,
 "f_234_poryadkovyy_nomer_etapa" bigint,
 "f_235_tip_etapa" text,
 "f_235_tip_etapa_id" text,
 "f_236_priznak_sistemnogo_etapa" boolean,
 "f_237_priznak_vozmozhnosti_redaktirovani" boolean,
 "f_238_tsvet_etapa" text,
 "f_238_tsvet_etapa_id" text,
 "f_239_id_prichiny_otkaza" text,
 "f_240_nazvanie_prichiny_otkaza" text,
 "f_240_nazvanie_prichiny_otkaza_id" text
);
CREATE TABLE public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 13 NOT NULL,
 "f_241_id_polya" text,
 "f_242_nazvanie_polya" text,
 "f_242_nazvanie_polya_id" text,
 "f_243_kod_polya" text,
 "f_243_kod_polya_id" text,
 "f_244_tip_polya" text,
 "f_244_tip_polya_id" text,
 "f_245_tip_sushchnosti_polya" text,
 "f_245_tip_sushchnosti_polya_id" text,
 "f_246_id_gruppy_poley" text,
 "f_247_nazvanie_gruppy_poley" text,
 "f_247_nazvanie_gruppy_poley_id" text,
 "f_248_poryadok_otobrazheniya_polya" text,
 "f_248_poryadok_otobrazheniya_polya_id" text,
 "f_249_id_dopustimogo_znacheniya_polya" text,
 "f_250_nazvanie_dopustimogo_znacheniya" text,
 "f_250_nazvanie_dopustimogo_znacheniya_id" text,
 "f_251_priznak_sistemnogo_polya" boolean,
 "f_252_priznak_obyazatelnosti_polya_v_crm" boolean,
 "f_253_id_etapov_na_kotoryh_pole_obyazate" text,
 "f_254_priznak_dostupnosti_redaktirovaniy" boolean,
 "f_255_priznak_mnozhestvennogo_znacheniya" boolean
);
CREATE TABLE public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" (
 "record_id" bigint NOT NULL,
 "section_id" integer DEFAULT 14 NOT NULL,
 "f_256_id_tipa_zadachi" text,
 "f_257_nazvanie_tipa_zadachi" text,
 "f_257_nazvanie_tipa_zadachi_id" text,
 "f_258_id_ili_sistemnyy_klyuch_tipa_sobyt" text,
 "f_259_nazvanie_tipa_sobytiya" text,
 "f_259_nazvanie_tipa_sobytiya_id" text,
 "f_260_tip_sushchnosti_k_kotoroy_otnosits" text,
 "f_260_tip_sushchnosti_k_kotoroy_otnosits_id" text
);
ALTER TABLE public."source_record_versions" ADD CONSTRAINT "source_record_versions_pkey" PRIMARY KEY (version_id);
ALTER TABLE public."source_record_versions" ADD CONSTRAINT "source_record_versions_record_id_version_no_key" UNIQUE (record_id, version_no);
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_check" CHECK ((((identity_origin = 'source'::text) AND (external_record_id IS NOT NULL) AND (key_registry_id IS NOT NULL) AND (record_key = external_record_id)) OR ((identity_origin = ANY (ARRAY['derived'::text, 'manual'::text])) AND (external_record_id IS NULL) AND (key_registry_id IS NULL))));
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_identity_origin_check" CHECK ((identity_origin = ANY (ARRAY['source'::text, 'derived'::text, 'manual'::text])));
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_timezone_resolution_check" CHECK ((timezone_resolution = ANY (ARRAY['explicit_offset'::text, 'unix_epoch'::text, 'account_timezone'::text, 'configured_source_zone'::text, 'unknown'::text])));
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_update_policy_check" CHECK ((update_policy = ANY (ARRAY['A1'::text, 'A2'::text, 'A3'::text, 'A4'::text, 'A5'::text, 'A6'::text])));
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_analysis_run_id_record_id_key" UNIQUE (analysis_run_id, record_id);
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_record_id_section_id_key" UNIQUE (record_id, section_id);
ALTER TABLE public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" ADD CONSTRAINT "src_01_amocrm_1_kontakty_vsya_klientskaya_baza_check" CHECK (((f_010_data_i_vremya_sozdaniya_kontakta_at IS NULL) OR (f_010_data_i_vremya_sozdaniya_kontakta_date IS NULL)));
ALTER TABLE public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" ADD CONSTRAINT "src_01_amocrm_1_kontakty_vsya_klientskaya_baza_check1" CHECK (((f_012_data_i_vremya_poslednego_izmeneniy_at IS NULL) OR (f_012_data_i_vremya_poslednego_izmeneniy_date IS NULL)));
ALTER TABLE public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" ADD CONSTRAINT "src_01_amocrm_1_kontakty_vsya_klientskaya_baza_section_id_check" CHECK ((section_id = 1));
ALTER TABLE public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" ADD CONSTRAINT "src_01_amocrm_1_kontakty_vsya_klientskaya_baza_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_02_amocrm_2_sdelki" ADD CONSTRAINT "src_02_amocrm_2_sdelki_check" CHECK (((f_030_data_i_vremya_sozdaniya_sdelki_at IS NULL) OR (f_030_data_i_vremya_sozdaniya_sdelki_date IS NULL)));
ALTER TABLE public."src_02_amocrm_2_sdelki" ADD CONSTRAINT "src_02_amocrm_2_sdelki_check1" CHECK (((f_031_data_i_vremya_izmeneniya_sdelki_at IS NULL) OR (f_031_data_i_vremya_izmeneniya_sdelki_date IS NULL)));
ALTER TABLE public."src_02_amocrm_2_sdelki" ADD CONSTRAINT "src_02_amocrm_2_sdelki_check2" CHECK (((f_032_data_i_vremya_zakrytiya_sdelki_at IS NULL) OR (f_032_data_i_vremya_zakrytiya_sdelki_date IS NULL)));
ALTER TABLE public."src_02_amocrm_2_sdelki" ADD CONSTRAINT "src_02_amocrm_2_sdelki_section_id_check" CHECK ((section_id = 2));
ALTER TABLE public."src_02_amocrm_2_sdelki" ADD CONSTRAINT "src_02_amocrm_2_sdelki_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" ADD CONSTRAINT "src_03_amocrm_3_polzovatelskie_polya_kartochki_sd_check" CHECK (((f_053_planiruemaya_data_uborki_at IS NULL) OR (f_053_planiruemaya_data_uborki_date IS NULL)));
ALTER TABLE public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" ADD CONSTRAINT "src_03_amocrm_3_polzovatelskie_polya_kartochki_sd_check1" CHECK (((f_054_vremya_nachala_uborki_at IS NULL) OR (f_054_vremya_nachala_uborki_date IS NULL)));
ALTER TABLE public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" ADD CONSTRAINT "src_03_amocrm_3_polzovatelskie_polya_kartochki_section_id_check" CHECK ((section_id = 3));
ALTER TABLE public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" ADD CONSTRAINT "src_03_amocrm_3_polzovatelskie_polya_kartochki_sd_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" ADD CONSTRAINT "src_04_amocrm_4_istoriya_izmeneniy_sdelok_check" CHECK (((f_085_data_i_vremya_izmeneniya_at IS NULL) OR (f_085_data_i_vremya_izmeneniya_date IS NULL)));
ALTER TABLE public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" ADD CONSTRAINT "src_04_amocrm_4_istoriya_izmeneniy_sdelok_section_id_check" CHECK ((section_id = 4));
ALTER TABLE public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" ADD CONSTRAINT "src_04_amocrm_4_istoriya_izmeneniy_sdelok_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" ADD CONSTRAINT "src_05_amocrm_5_istoriya_izmeneniy_kontaktov_check" CHECK (((f_111_data_i_vremya_sobytiya_at IS NULL) OR (f_111_data_i_vremya_sobytiya_date IS NULL)));
ALTER TABLE public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" ADD CONSTRAINT "src_05_amocrm_5_istoriya_izmeneniy_kontaktov_section_id_check" CHECK ((section_id = 5));
ALTER TABLE public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" ADD CONSTRAINT "src_05_amocrm_5_istoriya_izmeneniy_kontaktov_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_06_amocrm_6_primechaniya" ADD CONSTRAINT "src_06_amocrm_6_primechaniya_check" CHECK (((f_135_data_i_vremya_sozdaniya_at IS NULL) OR (f_135_data_i_vremya_sozdaniya_date IS NULL)));
ALTER TABLE public."src_06_amocrm_6_primechaniya" ADD CONSTRAINT "src_06_amocrm_6_primechaniya_check1" CHECK (((f_136_data_i_vremya_redaktirovaniya_at IS NULL) OR (f_136_data_i_vremya_redaktirovaniya_date IS NULL)));
ALTER TABLE public."src_06_amocrm_6_primechaniya" ADD CONSTRAINT "src_06_amocrm_6_primechaniya_section_id_check" CHECK ((section_id = 6));
ALTER TABLE public."src_06_amocrm_6_primechaniya" ADD CONSTRAINT "src_06_amocrm_6_primechaniya_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" ADD CONSTRAINT "src_07_amocrm_7_zvonki_zaregistrirovannye_v_am_section_id_check" CHECK ((section_id = 7));
ALTER TABLE public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" ADD CONSTRAINT "src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr_check" CHECK (((f_150_data_i_vremya_zvonka_at IS NULL) OR (f_150_data_i_vremya_zvonka_date IS NULL)));
ALTER TABLE public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" ADD CONSTRAINT "src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_10_amocrm_10_besedy_i_chaty_amocrm" ADD CONSTRAINT "src_10_amocrm_10_besedy_i_chaty_amocrm_check" CHECK (((f_207_data_i_vremya_sozdaniya_besedy_at IS NULL) OR (f_207_data_i_vremya_sozdaniya_besedy_date IS NULL)));
ALTER TABLE public."src_10_amocrm_10_besedy_i_chaty_amocrm" ADD CONSTRAINT "src_10_amocrm_10_besedy_i_chaty_amocrm_check1" CHECK (((f_208_data_i_vremya_zakrytiya_besedy_at IS NULL) OR (f_208_data_i_vremya_zakrytiya_besedy_date IS NULL)));
ALTER TABLE public."src_10_amocrm_10_besedy_i_chaty_amocrm" ADD CONSTRAINT "src_10_amocrm_10_besedy_i_chaty_amocrm_check2" CHECK (((f_216_data_i_vremya_soobshcheniya_at IS NULL) OR (f_216_data_i_vremya_soobshcheniya_date IS NULL)));
ALTER TABLE public."src_10_amocrm_10_besedy_i_chaty_amocrm" ADD CONSTRAINT "src_10_amocrm_10_besedy_i_chaty_amocrm_section_id_check" CHECK ((section_id = 10));
ALTER TABLE public."src_10_amocrm_10_besedy_i_chaty_amocrm" ADD CONSTRAINT "src_10_amocrm_10_besedy_i_chaty_amocrm_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_11_amocrm_11_spravochnik_sotrudnikov" ADD CONSTRAINT "src_11_amocrm_11_spravochnik_sotrudnikov_section_id_check" CHECK ((section_id = 11));
ALTER TABLE public."src_11_amocrm_11_spravochnik_sotrudnikov" ADD CONSTRAINT "src_11_amocrm_11_spravochnik_sotrudnikov_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_12_amocrm_12_spravochnik_voronki_i_etapov" ADD CONSTRAINT "src_12_amocrm_12_spravochnik_voronki_i_etapov_section_id_check" CHECK ((section_id = 12));
ALTER TABLE public."src_12_amocrm_12_spravochnik_voronki_i_etapov" ADD CONSTRAINT "src_12_amocrm_12_spravochnik_voronki_i_etapov_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" ADD CONSTRAINT "src_13_amocrm_13_spravochnik_polzovatelskih_po_section_id_check" CHECK ((section_id = 13));
ALTER TABLE public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" ADD CONSTRAINT "src_13_amocrm_13_spravochnik_polzovatelskih_poley_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" ADD CONSTRAINT "src_14_amocrm_14_spravochnik_tipov_zadach_i_so_section_id_check" CHECK ((section_id = 14));
ALTER TABLE public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" ADD CONSTRAINT "src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt_pkey" PRIMARY KEY (record_id);
ALTER TABLE public."source_record_versions" ADD CONSTRAINT "source_record_versions_record_id_fkey" FOREIGN KEY (record_id) REFERENCES source_records(record_id);
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_analysis_run_id_fkey" FOREIGN KEY (analysis_run_id) REFERENCES analysis_runs(analysis_run_id);
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_ingestion_run_id_fkey" FOREIGN KEY (ingestion_run_id) REFERENCES ingestion_runs(run_id);
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_section_id_fkey" FOREIGN KEY (section_id) REFERENCES field_sections(section_id);
ALTER TABLE public."source_records" ADD CONSTRAINT "source_records_section_id_key_registry_id_fkey" FOREIGN KEY (section_id, key_registry_id) REFERENCES record_identity_fields(section_id, registry_id);
CREATE UNIQUE INDEX uq_source_records_source_key ON public.source_records(section_id,record_kind,record_key) WHERE analysis_run_id IS NULL;
CREATE OR REPLACE FUNCTION public.preserve_source_record_history()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'public', 'pg_temp'
AS $function$
DECLARE history_table text; snapshot jsonb; next_version integer;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Source records are retained'; END IF;
 IF OLD.update_policy='A2' THEN RAISE EXCEPTION 'A2 event records are append-only'; END IF;
 IF OLD.record_id IS DISTINCT FROM NEW.record_id OR OLD.section_id IS DISTINCT FROM NEW.section_id OR OLD.update_policy IS DISTINCT FROM NEW.update_policy OR OLD.record_key IS DISTINCT FROM NEW.record_key OR OLD.record_kind IS DISTINCT FROM NEW.record_kind THEN
   RAISE EXCEPTION 'Source identity and update policy are immutable';
 END IF;
 SELECT storage_table INTO history_table FROM public.field_registry WHERE section_id=OLD.section_id ORDER BY registry_id LIMIT 1;
 IF history_table IS NOT NULL THEN
   IF history_table !~ '^src_[0-9]{2}_[a-z0-9_]+$' THEN RAISE EXCEPTION 'Unapproved history table'; END IF;
   EXECUTE format('SELECT to_jsonb(t) FROM public.%I t WHERE record_id=$1',history_table) INTO snapshot USING OLD.record_id;
 END IF;
 SELECT COALESCE(MAX(version_no),0)+1 INTO next_version FROM public.source_record_versions WHERE record_id=OLD.record_id;
 INSERT INTO public.source_record_versions(record_id,version_no,source_updated_at,content_hash,raw_payload,normalized_snapshot)
 VALUES(OLD.record_id,next_version,OLD.source_updated_at,md5(OLD.raw_payload::text || COALESCE(snapshot::text,'')),OLD.raw_payload,COALESCE(snapshot,'{}'::jsonb));
 RETURN NEW;
END $function$
;
CREATE OR REPLACE FUNCTION public.prevent_version_mutation()
 RETURNS trigger
 LANGUAGE plpgsql
 SET search_path TO 'pg_catalog', 'public', 'pg_temp'
AS $function$
BEGIN
 RAISE EXCEPTION 'source_record_versions are append-only';
END;
$function$
;
CREATE OR REPLACE FUNCTION public.snapshot_source_section_row()
 RETURNS trigger
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'pg_catalog', 'public', 'pg_temp'
AS $function$
DECLARE source_policy text; old_payload jsonb; source_updated timestamptz; next_version integer;
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Section rows are retained'; END IF;
 IF to_jsonb(OLD)=to_jsonb(NEW) THEN RETURN NEW; END IF;
 IF OLD.record_id IS DISTINCT FROM NEW.record_id OR OLD.section_id IS DISTINCT FROM NEW.section_id THEN
   RAISE EXCEPTION 'Legacy rekey requires separate owner maintenance';
 END IF;
 SELECT update_policy,raw_payload,source_updated_at INTO STRICT source_policy,old_payload,source_updated
 FROM public.source_records WHERE record_id=OLD.record_id AND section_id=OLD.section_id FOR UPDATE;
 IF source_policy='A2' THEN RAISE EXCEPTION 'A2 event rows are append-only'; END IF;
 SELECT COALESCE(MAX(version_no),0)+1 INTO next_version FROM public.source_record_versions WHERE record_id=OLD.record_id;
 INSERT INTO public.source_record_versions(record_id,version_no,source_updated_at,content_hash,raw_payload,normalized_snapshot)
 VALUES(OLD.record_id,next_version,source_updated,md5(COALESCE(old_payload::text,'') || to_jsonb(OLD)::text),COALESCE(old_payload,'{}'::jsonb),to_jsonb(OLD));
 RETURN NEW;
END $function$
;
CREATE TRIGGER preserve_history BEFORE UPDATE OR DELETE ON public.source_records FOR EACH ROW EXECUTE FUNCTION public.preserve_source_record_history();
CREATE TRIGGER no_version_mutation BEFORE UPDATE OR DELETE ON public.source_record_versions FOR EACH ROW EXECUTE FUNCTION public.prevent_version_mutation();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_02_amocrm_2_sdelki" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_06_amocrm_6_primechaniya" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_10_amocrm_10_besedy_i_chaty_amocrm" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_11_amocrm_11_spravochnik_sotrudnikov" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_12_amocrm_12_spravochnik_voronki_i_etapov" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();
CREATE TRIGGER snapshot_row BEFORE UPDATE OR DELETE ON public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" FOR EACH ROW EXECUTE FUNCTION public.snapshot_source_section_row();

-- Restricted caller and trigger owner, with the live RLS expressions.
DO $roles$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='avenue_amocrm') THEN
  CREATE ROLE avenue_amocrm LOGIN PASSWORD 'fixture' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
 END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='avenue_history_writer') THEN
  CREATE ROLE avenue_history_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
 END IF;
END $roles$;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO avenue_amocrm,avenue_history_writer;
GRANT SELECT ON public.field_sections,public.field_registry,public.record_identity_fields,public.source_record_versions TO avenue_amocrm;
GRANT SELECT,INSERT,UPDATE ON public.source_records,public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza",public."src_02_amocrm_2_sdelki",public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd",public."src_04_amocrm_4_istoriya_izmeneniy_sdelok",public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov",public."src_06_amocrm_6_primechaniya",public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr",public."src_10_amocrm_10_besedy_i_chaty_amocrm",public."src_11_amocrm_11_spravochnik_sotrudnikov",public."src_12_amocrm_12_spravochnik_voronki_i_etapov",public."src_13_amocrm_13_spravochnik_polzovatelskih_poley",public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" TO avenue_amocrm;
GRANT USAGE,SELECT ON SEQUENCE public.source_records_record_id_seq TO avenue_amocrm;
GRANT SELECT,UPDATE(ingested_at) ON public.source_records TO avenue_history_writer;
GRANT SELECT ON public.field_registry,public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza",public."src_02_amocrm_2_sdelki",public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd",public."src_04_amocrm_4_istoriya_izmeneniy_sdelok",public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov",public."src_06_amocrm_6_primechaniya",public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr",public."src_10_amocrm_10_besedy_i_chaty_amocrm",public."src_11_amocrm_11_spravochnik_sotrudnikov",public."src_12_amocrm_12_spravochnik_voronki_i_etapov",public."src_13_amocrm_13_spravochnik_polzovatelskih_poley",public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" TO avenue_history_writer;
GRANT SELECT,INSERT ON public.source_record_versions TO avenue_history_writer;
GRANT USAGE ON SEQUENCE public.source_record_versions_version_id_seq TO avenue_history_writer;
ALTER TABLE public."field_registry" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."field_sections" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."record_identity_fields" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."source_record_versions" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."source_records" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_02_amocrm_2_sdelki" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_06_amocrm_6_primechaniya" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_10_amocrm_10_besedy_i_chaty_amocrm" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_11_amocrm_11_spravochnik_sotrudnikov" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_12_amocrm_12_spravochnik_voronki_i_etapov" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" ENABLE ROW LEVEL SECURITY;
ALTER TABLE public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" ENABLE ROW LEVEL SECURITY;
CREATE POLICY "avenue_amocrm_read" ON public."field_registry" FOR SELECT TO "avenue_amocrm" USING (true);
CREATE POLICY "history_read" ON public."field_registry" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_read" ON public."field_sections" FOR SELECT TO "avenue_amocrm" USING (true);
CREATE POLICY "avenue_amocrm_read" ON public."record_identity_fields" FOR SELECT TO "avenue_amocrm" USING (true);
CREATE POLICY "avenue_amocrm_read" ON public."source_record_versions" FOR SELECT TO "avenue_amocrm" USING ((EXISTS ( SELECT 1
   FROM source_records s
  WHERE (s.record_id = source_record_versions.record_id))));
CREATE POLICY "history_append" ON public."source_record_versions" FOR INSERT TO "avenue_history_writer" WITH CHECK (true);
CREATE POLICY "history_read" ON public."source_record_versions" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."source_records" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = ANY ('{1,2,3,4,5,6,7,10,11,12,13,14}'::integer[])) AND (analysis_run_id IS NULL) AND (update_policy =
CASE
    WHEN (section_id = ANY (ARRAY[4, 5])) THEN 'A2'::text
    WHEN (section_id = ANY (ARRAY[11, 12, 13, 14])) THEN 'A3'::text
    ELSE 'A1'::text
END)));
CREATE POLICY "avenue_amocrm_read" ON public."source_records" FOR SELECT TO "avenue_amocrm" USING (((section_id = ANY ('{1,2,3,4,5,6,7,10,11,12,13,14}'::integer[])) AND (analysis_run_id IS NULL)));
CREATE POLICY "avenue_amocrm_update" ON public."source_records" FOR UPDATE TO "avenue_amocrm" USING (((section_id = ANY ('{1,2,3,4,5,6,7,10,11,12,13,14}'::integer[])) AND (analysis_run_id IS NULL))) WITH CHECK (((section_id = ANY ('{1,2,3,4,5,6,7,10,11,12,13,14}'::integer[])) AND (analysis_run_id IS NULL) AND (update_policy =
CASE
    WHEN (section_id = ANY (ARRAY[4, 5])) THEN 'A2'::text
    WHEN (section_id = ANY (ARRAY[11, 12, 13, 14])) THEN 'A3'::text
    ELSE 'A1'::text
END)));
CREATE POLICY "history_lock" ON public."source_records" FOR UPDATE TO "avenue_history_writer" USING (true) WITH CHECK (true);
CREATE POLICY "history_read" ON public."source_records" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 1) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_01_amocrm_1_kontakty_vsya_klientskaya_baza.record_id) AND (s.section_id = 1) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" FOR SELECT TO "avenue_amocrm" USING ((section_id = 1));
CREATE POLICY "avenue_amocrm_update" ON public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 1)) WITH CHECK (((section_id = 1) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_01_amocrm_1_kontakty_vsya_klientskaya_baza.record_id) AND (s.section_id = 1) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_01_amocrm_1_kontakty_vsya_klientskaya_baza" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_02_amocrm_2_sdelki" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 2) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_02_amocrm_2_sdelki.record_id) AND (s.section_id = 2) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_02_amocrm_2_sdelki" FOR SELECT TO "avenue_amocrm" USING ((section_id = 2));
CREATE POLICY "avenue_amocrm_update" ON public."src_02_amocrm_2_sdelki" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 2)) WITH CHECK (((section_id = 2) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_02_amocrm_2_sdelki.record_id) AND (s.section_id = 2) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_02_amocrm_2_sdelki" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 3) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_03_amocrm_3_polzovatelskie_polya_kartochki_sd.record_id) AND (s.section_id = 3) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" FOR SELECT TO "avenue_amocrm" USING ((section_id = 3));
CREATE POLICY "avenue_amocrm_update" ON public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 3)) WITH CHECK (((section_id = 3) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_03_amocrm_3_polzovatelskie_polya_kartochki_sd.record_id) AND (s.section_id = 3) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_03_amocrm_3_polzovatelskie_polya_kartochki_sd" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 4) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_04_amocrm_4_istoriya_izmeneniy_sdelok.record_id) AND (s.section_id = 4) AND (s.update_policy = 'A2'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" FOR SELECT TO "avenue_amocrm" USING ((section_id = 4));
CREATE POLICY "avenue_amocrm_update" ON public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 4)) WITH CHECK (((section_id = 4) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_04_amocrm_4_istoriya_izmeneniy_sdelok.record_id) AND (s.section_id = 4) AND (s.update_policy = 'A2'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_04_amocrm_4_istoriya_izmeneniy_sdelok" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 5) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_05_amocrm_5_istoriya_izmeneniy_kontaktov.record_id) AND (s.section_id = 5) AND (s.update_policy = 'A2'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" FOR SELECT TO "avenue_amocrm" USING ((section_id = 5));
CREATE POLICY "avenue_amocrm_update" ON public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 5)) WITH CHECK (((section_id = 5) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_05_amocrm_5_istoriya_izmeneniy_kontaktov.record_id) AND (s.section_id = 5) AND (s.update_policy = 'A2'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_05_amocrm_5_istoriya_izmeneniy_kontaktov" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_06_amocrm_6_primechaniya" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 6) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_06_amocrm_6_primechaniya.record_id) AND (s.section_id = 6) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_06_amocrm_6_primechaniya" FOR SELECT TO "avenue_amocrm" USING ((section_id = 6));
CREATE POLICY "avenue_amocrm_update" ON public."src_06_amocrm_6_primechaniya" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 6)) WITH CHECK (((section_id = 6) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_06_amocrm_6_primechaniya.record_id) AND (s.section_id = 6) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_06_amocrm_6_primechaniya" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 7) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr.record_id) AND (s.section_id = 7) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" FOR SELECT TO "avenue_amocrm" USING ((section_id = 7));
CREATE POLICY "avenue_amocrm_update" ON public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 7)) WITH CHECK (((section_id = 7) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr.record_id) AND (s.section_id = 7) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_10_amocrm_10_besedy_i_chaty_amocrm" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 10) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_10_amocrm_10_besedy_i_chaty_amocrm.record_id) AND (s.section_id = 10) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_10_amocrm_10_besedy_i_chaty_amocrm" FOR SELECT TO "avenue_amocrm" USING ((section_id = 10));
CREATE POLICY "avenue_amocrm_update" ON public."src_10_amocrm_10_besedy_i_chaty_amocrm" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 10)) WITH CHECK (((section_id = 10) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_10_amocrm_10_besedy_i_chaty_amocrm.record_id) AND (s.section_id = 10) AND (s.update_policy = 'A1'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_10_amocrm_10_besedy_i_chaty_amocrm" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_11_amocrm_11_spravochnik_sotrudnikov" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 11) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_11_amocrm_11_spravochnik_sotrudnikov.record_id) AND (s.section_id = 11) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_11_amocrm_11_spravochnik_sotrudnikov" FOR SELECT TO "avenue_amocrm" USING ((section_id = 11));
CREATE POLICY "avenue_amocrm_update" ON public."src_11_amocrm_11_spravochnik_sotrudnikov" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 11)) WITH CHECK (((section_id = 11) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_11_amocrm_11_spravochnik_sotrudnikov.record_id) AND (s.section_id = 11) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_11_amocrm_11_spravochnik_sotrudnikov" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_12_amocrm_12_spravochnik_voronki_i_etapov" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 12) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_12_amocrm_12_spravochnik_voronki_i_etapov.record_id) AND (s.section_id = 12) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_12_amocrm_12_spravochnik_voronki_i_etapov" FOR SELECT TO "avenue_amocrm" USING ((section_id = 12));
CREATE POLICY "avenue_amocrm_update" ON public."src_12_amocrm_12_spravochnik_voronki_i_etapov" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 12)) WITH CHECK (((section_id = 12) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_12_amocrm_12_spravochnik_voronki_i_etapov.record_id) AND (s.section_id = 12) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_12_amocrm_12_spravochnik_voronki_i_etapov" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 13) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_13_amocrm_13_spravochnik_polzovatelskih_poley.record_id) AND (s.section_id = 13) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" FOR SELECT TO "avenue_amocrm" USING ((section_id = 13));
CREATE POLICY "avenue_amocrm_update" ON public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 13)) WITH CHECK (((section_id = 13) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_13_amocrm_13_spravochnik_polzovatelskih_poley.record_id) AND (s.section_id = 13) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_13_amocrm_13_spravochnik_polzovatelskih_poley" FOR SELECT TO "avenue_history_writer" USING (true);
CREATE POLICY "avenue_amocrm_insert" ON public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" FOR INSERT TO "avenue_amocrm" WITH CHECK (((section_id = 14) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt.record_id) AND (s.section_id = 14) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "avenue_amocrm_read" ON public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" FOR SELECT TO "avenue_amocrm" USING ((section_id = 14));
CREATE POLICY "avenue_amocrm_update" ON public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" FOR UPDATE TO "avenue_amocrm" USING ((section_id = 14)) WITH CHECK (((section_id = 14) AND (EXISTS ( SELECT 1
   FROM source_records s
  WHERE ((s.record_id = src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt.record_id) AND (s.section_id = 14) AND (s.update_policy = 'A3'::text) AND (s.analysis_run_id IS NULL))))));
CREATE POLICY "history_read" ON public."src_14_amocrm_14_spravochnik_tipov_zadach_i_sobyt" FOR SELECT TO "avenue_history_writer" USING (true);
ALTER FUNCTION public.preserve_source_record_history() OWNER TO avenue_history_writer;
ALTER FUNCTION public.snapshot_source_section_row() OWNER TO avenue_history_writer;
REVOKE EXECUTE ON FUNCTION public.preserve_source_record_history(),public.snapshot_source_section_row() FROM PUBLIC,avenue_amocrm;
