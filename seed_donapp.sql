-- Datos iniciales de Donapp para las tablas de Django (core_*).
-- Uso: despues de "py manage.py migrate", ejecutar con psql:
--   psql -U postgres -d Donapp -f seed_donapp.sql
-- Es repetible: vacia las tablas core_* y las vuelve a llenar.

SET client_encoding = 'UTF8';
BEGIN;

TRUNCATE core_correcciondatos, core_visitaobservacion, core_visitadomiciliaria,
         core_donacionusuario, core_asignacionstock, core_movimientostock,
         core_bitacora, core_notificacion, core_solicitud, core_donacion, core_evento,
         core_categoria, core_usuario RESTART IDENTITY CASCADE;

-- ============ USUARIOS ============
-- Contrasenas de Emily y DuvanT: mismos hashes bcrypt de antes, en formato Django.
-- Usuarios de prueba: pepito@correo.com -> contrasena "pepito"
--                     asistente@correo.com -> contrasena "asistente"
INSERT INTO core_usuario
 (id, password, last_login, is_superuser, nombre, apellido, tipo_documento, num_documento,
  fecha_nacimiento, direccion, email, telefono, necesidad, prioridad, prioridad_verificada_en,
  observacion_visita, estado, rol)
VALUES
 (1, 'bcrypt$$2b$12$uaAk0qtwFlDTiU.5eQmHY..jY2pfZbEQAo0A8dxFYVDxRKuf64eaO', NULL, true,
  'Emily', 'Santana', 'CC', '1016834260', '2006-12-20', 'Calle 70 Sur # 73-45, Ciudad Bolívar, Bogotá',
  'emisantvega@gmail.com', '3202006777', NULL, NULL, NULL, NULL, 'activo', 'administrador'),
 (2, 'bcrypt$$2b$10$kRS/B6yhX/rOiXB4D81sCeYMBG7nGB8u9TCotUWX32k/VO3mA49qq', NULL, true,
  'Duvan', 'Timote', 'CC', '1023381752', '2008-10-16', 'Carrera 119 # 132-20, Barrio Lisboa, Bogotá',
  'duvantimote16@gmail.com', '3213669365', NULL, NULL, NULL, NULL, 'activo', 'administrador'),
 (3, 'pbkdf2_sha256$1200000$WjxAl3AgCeOKecj0vuPE0S$qnlkfWlYtcuMTpvwAS4RvvQ3hmCSStH0zMUyekGkQ9w=', NULL, false,
  'Pepito', 'Pérez Rodríguez', 'CC', '1012345678', '1995-05-10', 'Calle 75 Sur # 73-20, Sierra Morena, Bogotá',
  'pepito@correo.com', '3001234567', 'Apoyo alimentario y un teléfono para buscar empleo', 'media', '2026-11-20 10:00:00-05',
  'Hogar de cuatro personas con ingresos inestables; se confirma la necesidad reportada.', 'activo', 'donante'),
 (4, 'pbkdf2_sha256$1200000$WGd71M88437WprQetlW8oj$E3ilYhmCQsviBUt2IwohnIonQcK14whV50Uqv4MtZZg=', NULL, false,
  'Laura', 'Gómez Rojas', 'CC', '1019876543', '1995-05-11', 'Transversal 73 H Bis # 75B-10 Sur, Bogotá',
  'asistente@correo.com', '3105558214', NULL, NULL, NULL, NULL, 'activo', 'asistente');
-- La prioridad y la necesidad solo aplican a donantes/solicitantes; en el personal quedan vacías a propósito.

-- ============ CATEGORIAS ============
INSERT INTO core_categoria (id, nombre, creado_por_id) VALUES
 (1,'Alimentos No Perecederos',1),(2,'Granos y Legumbres',2),(3,'Aceites y Grasas',1),
 (4,'Enlatados Varios',2),(5,'Leche en Polvo o Larga Vida',1),(6,'Suplementos Nutricionales Infantiles',2),
 (7,'Frutas y Verduras Frescas',1),(8,'Ropa para Bebés',2),(9,'Ropa para Niños y Niñas',1),
 (10,'Ropa para Adultos',2),(11,'Ropa Térmica y Chaquetas',1),(12,'Calzado Deportivo',2),
 (13,'Calzado Escolar',1),(14,'Calzado para Adultos',2),(15,'Muebles de Alcoba',1),
 (16,'Muebles de Sala y Comedor',2),(17,'Colchones y Colchonetas',1),(18,'Cobijas y Mantas',2),
 (19,'Sábanas y Fundas',1),(20,'Toallas y Paños',2),(21,'Utensilios de Cocina, Ollas y Vajilla',1),
 (22,'Electrodomésticos Pequeños',2),(23,'Cuadernos y Papelería',1),(24,'Libros de Texto Escolares',2),
 (25,'Literatura y Cuentos',1),(26,'Maletas y Morrales',2),(27,'Diccionarios y Enciclopedias',1),
 (28,'Instrumentos Musicales',2),(29,'Kits de Arte y Pintura',1),(30,'Computadores de Escritorio',2),
 (31,'Portátiles y Laptops',1),(32,'Tablets y Tablets Educativas',2),(33,'Teléfonos Móviles',1),
 (34,'Periféricos: Mouse, Teclado, Cámaras',2),(35,'Pañales Desechables',1),
 (36,'Productos de Aseo Personal',2),(37,'Higiene Femenina',1),(38,'Jabones y Detergentes',2),
 (39,'Elementos de Bioseguridad: Tapabocas',1),(40,'Juguetería Didáctica',2),
 (41,'Artículos Deportivos: Balones y Lazos',1),(42,'Juegos de Mesa',2);

-- ============ EVENTOS ============
INSERT INTO core_evento
 (id, nombre, contenido, imagen, fecha_publicacion, fecha_inicio, fecha_fin, lugar, estado)
VALUES
 (1,'Entrega de Mercados','Jornada de entrega de mercados a familias beneficiarias registradas.',NULL,
  '2026-01-20','2026-02-03','2026-02-03','Transversal 73 H Bis #75B 46 Sur, Barrio Sierra Morena V Sector','finalizado'),
 (2,'Entrega de Celulares','Jornada de entrega de dispositivos móviles donados a solicitantes aprobados.',NULL,
  '2026-02-16','2026-03-01','2026-03-02','Transversal 73 H Bis #75B 46 Sur, Barrio Sierra Morena V Sector','finalizado'),
 (3,'Jornada Navideña Solidaria','Recolección y entrega de mercados, ropa y juguetes para las familias de la comunidad.',NULL,
  '2026-12-01','2026-12-19','2026-12-20','Transversal 73 H Bis #75B 46 Sur, Barrio Sierra Morena V Sector','publicado');

-- ============ DONACIONES ============
-- stock = unidades que quedan disponibles (ya descontadas las reservadas).
INSERT INTO core_donacion
 (id, descripcion, imagen, estado, fecha_creacion, observacion, stock, categoria_id, fecha_vencimiento, atributos)
VALUES
 (1,'Azúcar blanca de un kilo',NULL,'aprobada','2026-11-05 09:00:00-05','Empaque sellado y en buen estado.',9,1,
  '2027-08-30',NULL),
 (2,'Celular Motorola azul',NULL,'aprobada','2026-11-06 10:30:00-05','Probado: enciende, carga y recibe llamadas.',1,33,
  NULL,'{"condicion": "Usado en buen estado", "tiempo_uso": "De 1 a 3 años"}');

INSERT INTO core_donacionusuario (id, fecha_creacion, donante_id, donacion_id) VALUES
 (1,'2026-11-05',3,1),
 (2,'2026-11-06',3,2);

-- ============ SOLICITUDES ============
INSERT INTO core_solicitud
 (id, descripcion, estado, fecha_creacion, observacion, solicitante_id, categoria_id, gestor_id,
  cantidad, articulo, prioridad_verificada_en)
VALUES
 (1,'Azúcar para el mercado del hogar','aprobada','2026-11-22 08:00:00-05','Retirar en la sede de la fundación.',
  3,1,1,1,'Azúcar blanca de un kilo','2026-11-20 10:00:00-05'),
 (2,'Celular para buscar empleo','pendiente','2026-12-02 11:15:00-05','En revisión por el equipo.',
  3,33,4,1,'Celular Motorola azul','2026-11-20 10:00:00-05');

INSERT INTO core_asignacionstock (id, solicitud_id, donacion_id, cantidad, estado, fecha) VALUES
 (1,1,1,1,'reservada','2026-11-22 09:00:00-05');

-- ============ VISITA DOMICILIARIA ============
INSERT INTO core_visitadomiciliaria
 (id, usuario_id, gestor_id, direccion, motivo, fecha_preferida, estado, observacion,
  fecha_solicitud, fecha_resolucion, prioridad_resultante)
VALUES
 (1,3,4,'Calle 75 Sur # 73-20, Sierra Morena, Bogotá','Verificar la necesidad de apoyo alimentario reportada',
  '2026-11-20','realizada','Visita cumplida; se asigna prioridad media.',
  '2026-11-12 07:38:22-05','2026-11-20 10:00:00-05','media');

INSERT INTO core_visitaobservacion (id, visita_id, usuario_id, texto, fecha) VALUES
 (1,1,4,'Hogar de cuatro personas con ingresos inestables; se confirma la necesidad reportada.','2026-11-20 10:00:00-05');

-- ============ Reiniciar secuencias de ids ============
SELECT setval(pg_get_serial_sequence('core_usuario','id'), (SELECT max(id) FROM core_usuario));
SELECT setval(pg_get_serial_sequence('core_categoria','id'), (SELECT max(id) FROM core_categoria));
SELECT setval(pg_get_serial_sequence('core_evento','id'), (SELECT max(id) FROM core_evento));
SELECT setval(pg_get_serial_sequence('core_donacion','id'), (SELECT max(id) FROM core_donacion));
SELECT setval(pg_get_serial_sequence('core_donacionusuario','id'), (SELECT max(id) FROM core_donacionusuario));
SELECT setval(pg_get_serial_sequence('core_solicitud','id'), (SELECT max(id) FROM core_solicitud));
SELECT setval(pg_get_serial_sequence('core_visitadomiciliaria','id'), (SELECT max(id) FROM core_visitadomiciliaria));
SELECT setval(pg_get_serial_sequence('core_visitaobservacion','id'), (SELECT max(id) FROM core_visitaobservacion));
SELECT setval(pg_get_serial_sequence('core_asignacionstock','id'), (SELECT max(id) FROM core_asignacionstock));

COMMIT;
