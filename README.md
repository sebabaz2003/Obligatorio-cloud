# Obligatorio - Implementación de Soluciones Cloud

Universidad ORT Uruguay - Analista en Infraestructura Informática - 2026

## Índice

1. Introducción y objetivo
2. Arquitectura de la solución
3. Seguridad y firewalling
4. Capa de aplicación
5. Base de datos y respaldos
6. Almacenamiento del WAR y adaptación a AWS Academy
7. Monitoreo y centralización de logs
8. Estructura del repositorio
9. Requisitos y dependencias
10. Instructivo de despliegue
11. Outputs de Terraform
12. Validación de la infraestructura
13. Pruebas realizadas y resultados
14. Diagnóstico de problemas frecuentes
15. Referencias

## 1. Introducción y objetivo

En este obligatorio realizamos el despliegue de Lunaro Shop, una aplicación de comercio electrónico, sobre AWS. La idea del proyecto es resolver el problema planteado en la letra, donde una empresa necesita soportar un aumento de tráfico en su página web sin que se vea afectado el servicio. Utilizamos Terraform para automatizar la creación de la infraestructura en AWS Academy. Buscamos que la solución sea segura, tolerante a fallas y que pueda aumentar o disminuir su capacidad según la demanda. También incorporamos el monitoreo y la centralización de logs.

## 2. Arquitectura de la solución

La infraestructura se encuentra en la región "us-east-1". Contamos con un balanceador de carga público que recibe las solicitudes de los usuarios y las distribuye entre las instancias EC2. Estas instancias ejecutan la aplicación y se comunican con una base de datos PostgreSQL en RDS. Tanto los servidores de aplicación como la base de datos se encuentran en subredes privadas. Distribuimos los recursos en dos zonas de disponibilidad para reducir el impacto de una falla.

### 2.1. Diagrama de arquitectura

<table align="center">
  <tr>
    <td>
      <img width="900"
        alt="Arquitectura AWS de Lunaro Shop (2)"
        src="https://github.com/user-attachments/assets/a37c5471-c08d-4168-bdda-611f80812fba" />
    </td>
  </tr>
</table>

### 2.2. Networking

Creamos una VPC con el bloque CIDR "10.0.0.0/16" y seis subredes:

1. "public_az1": "10.0.0.0/24", pública, AZ 1.
2. "public_az2": "10.0.1.0/24", pública, AZ 2.
3. "app_az1": "10.0.2.0/24", privada de aplicación, AZ 1.
4. "app_az2": "10.0.3.0/24", privada de aplicación, AZ 2.
5. "db_az1": "10.0.4.0/24", privada de base de datos, AZ 1.
6. "db_az2": "10.0.5.0/24", privada de base de datos, AZ 2.

Las zonas de disponibilidad se seleccionan dinámicamente en Terraform. En el despliegue realizado utilizamos "us-east-1a" y "us-east-1b".

Las dos subredes públicas comparten una tabla de rutas con una ruta por defecto ("0.0.0.0/0") hacia el Internet Gateway. Allí se encuentra el ALB. Cada subred privada tiene su propia tabla de rutas y no cuenta con una ruta por defecto hacia Internet. Las tablas de las subredes de aplicación tienen además la ruta de S3 que se crea al asociar el Gateway Endpoint. La VPC tiene habilitada la resolución DNS y los nombres DNS. Las EC2 no reciben IP públicas.

### 2.3. VPC Endpoints

Decidimos no utilizar NAT Gateway, ya que las instancias necesitan comunicarse únicamente con determinados servicios de AWS. Para esto utilizamos los siguientes endpoints:

1. S3 (Gateway Endpoint): descarga del WAR y de los paquetes de Amazon Linux necesarios durante la inicialización.
2. Secrets Manager (Interface Endpoint): obtención de las credenciales de PostgreSQL.
3. SSM y SSMMessages (Interface Endpoints): administración de las instancias mediante Systems Manager.
4. CloudWatch Logs (Interface Endpoint): envío de los logs de las instancias.

El endpoint de S3 se asocia a las tablas de rutas privadas de aplicación. Los cuatro endpoints de interfaz se encuentran en las dos subredes privadas de aplicación y tienen DNS privado habilitado.

## 3. Seguridad y firewalling

Utilizamos Security Groups para controlar el tráfico entre los distintos componentes. Se definieron seis grupos, con los siguientes accesos:

1. "sg-alb": permite tráfico entrante TCP 80 desde Internet ("0.0.0.0/0"). Permite tráfico saliente TCP 8080 hacia "sg-app".
2. "sg-app": permite tráfico entrante TCP 8080 únicamente desde "sg-alb". Permite tráfico saliente TCP 5432 hacia "sg-db" y TCP 443 hacia "0.0.0.0/0" para acceder a los servicios de AWS.
3. "sg-db": permite tráfico entrante TCP 5432 únicamente desde "sg-app".
4. "sg-vpce-secrets": permite tráfico entrante TCP 443 únicamente desde "sg-app".
5. "sg-vpce-ssm": permite tráfico entrante TCP 443 únicamente desde "sg-app".
6. "sg-vpce-logs": permite tráfico entrante TCP 443 únicamente desde "sg-app".

Los Security Groups son stateful, por lo que las respuestas de conexiones permitidas no requieren reglas inversas. El código no agrega reglas de salida para RDS ni para los grupos de los endpoints. El ALB es el único componente de la aplicación expuesto públicamente. No habilitamos SSH (puerto 22), ni acceso directo desde Internet a Tomcat o PostgreSQL. Si necesitamos ingresar a una EC2 utilizamos Session Manager. La regla de salida HTTPS de las EC2 permite cualquier destino IPv4 alcanzable. Como las subredes privadas no tienen NAT Gateway ni ruta por defecto hacia Internet, su conectividad está limitada por las rutas disponibles. Como mejora futura podríamos restringir esa regla a la prefix list de S3 y a los grupos de seguridad de los endpoints.

### 3.1. Credenciales y permisos

Utilizamos el perfil IAM "LabInstanceProfile" proporcionado por AWS Academy. El perfil debe contar con los permisos necesarios para acceder a S3, Secrets Manager, Systems Manager y CloudWatch Logs. También exigimos IMDSv2 en las EC2. Las credenciales de la base de datos se administran mediante Secrets Manager. Durante la inicialización se recuperan y se guardan en "/etc/ecommerce/app.env", con permisos "0600" (directorio con permisos "0700"). Tomcat utiliza este archivo para conectarse a PostgreSQL. No incluimos las credenciales de AWS, claves privadas ni archivos de estado de Terraform en GitHub. El bucket S3 tiene bloqueado el acceso público y RDS tiene el almacenamiento cifrado.

## 4. Capa de aplicación

### 4.1. Aplicación

La aplicación Lunaro Shop utiliza Spring Boot 3.2.5 y Java 17. El archivo utilizado para desplegarla está incluido en el repositorio:

"artifacts/catalogo-checkout-0.0.1-SNAPSHOT.war"

No es necesario compilar nuevamente la aplicación. La conexión a PostgreSQL se configura a través de las variables "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER" y "DB_PASSWORD".

### 4.2. EC2 y Launch Template

Los servidores de aplicación son instancias "t3.micro" con Amazon Linux 2023 (x86_64), Java 17 (Amazon Corretto) y Apache Tomcat 10. La AMI se obtiene dinámicamente mediante un parámetro público de Systems Manager.

El Launch Template define la configuración que deben tener todas las instancias nuevas. Mediante el archivo "modules/ec2/user_data.sh.tftpl" se automatizan los siguientes pasos:

1. Instalación de Java 17, Tomcat 10 y Python 3.
2. Descarga del WAR desde S3 y despliegue como "ROOT.war" en "/var/lib/tomcat10/webapps/".
3. Obtención de las credenciales de PostgreSQL y configuración de las variables de entorno de Tomcat mediante systemd.
4. Instalación y configuración de CloudWatch Agent.
5. Inicio y habilitación de Tomcat.

De esta manera, cuando el Auto Scaling Group crea una instancia, la aplicación se instala sin necesidad de configurarla manualmente. Los errores del agente de logs se registran sin impedir intencionalmente el inicio de Tomcat.

### 4.3. Application Load Balancer

El ALB "obligatorio-cloud-alb" se encuentra en las dos subredes públicas. Escucha solicitudes HTTP en el puerto 80 y las reenvía al Target Group "obligatorio-cloud-tg", donde se registran las EC2 en el puerto 8080.

Configuramos los Health Checks de la siguiente forma:

1. Ruta: "/".
2. Código HTTP esperado: 200.
3. Intervalo: 30 segundos.
4. Timeout: 5 segundos.
5. Umbral saludable: 2 comprobaciones.
6. Umbral no saludable: 3 comprobaciones.

También habilitamos sticky sessions mediante cookies del ALB con una duración de 3.600 segundos. Esto permite mantener la afinidad de un usuario con una instancia mientras esté disponible. No comprobamos específicamente la persistencia de las sesiones o del carrito ante la pérdida de un servidor.

### 4.4. Auto Scaling Group

El grupo "obligatorio-cloud-asg" utiliza las dos subredes privadas de aplicación y registra las instancias en el Target Group del ALB. Su configuración definitiva es:

1. Capacidad mínima: 2 instancias.
2. Capacidad deseada inicial: 2 instancias.
3. Capacidad máxima: 4 instancias.
4. Política de escalado: Target Tracking Scaling.
5. Métrica: "ASGAverageCPUUtilization".
6. Objetivo de CPU promedio: 60 %.
7. Health Check: ELB, con un período de gracia de 600 segundos.

Cuando aumenta el consumo de CPU de forma sostenida, el ASG puede agregar instancias (Scale Out). Cuando disminuye, puede reducir la capacidad (Scale In). También reemplaza las instancias que dejan de estar saludables, independientemente del escalado por demanda. Elegimos el 60 % para mantener margen antes de saturar la CPU y evitar crear instancias innecesariamente. La capacidad deseada puede variar automáticamente sin que Terraform la vuelva a establecer en dos, gracias a "ignore_changes" sobre "desired_capacity".

## 5. Base de datos y respaldos

Utilizamos Amazon RDS con PostgreSQL. La instancia se llama "obligatorio-cloud-postgres" y tiene la siguiente configuración:

1. Clase: "db.t3.micro".
2. Base de datos: "ecommerce_catalogo".
3. Usuario maestro: "appadmin", con contraseña administrada por Secrets Manager.
4. Puerto: 5432.
5. Almacenamiento: 20 GiB de tipo "gp2", cifrado.
6. Multi-AZ: habilitado.
7. Acceso público: deshabilitado.
8. Retención de respaldos automáticos: 7 días.

Multi-AZ permite disponer de una instancia standby en otra zona de disponibilidad, con replicación sincrónica y failover administrado por RDS. Esta instancia no funciona como una Read Replica para distribuir consultas de lectura. Los respaldos automáticos permiten recuperar los datos a un punto dentro de la ventana de restauración disponible. La redundancia Multi-AZ y los respaldos resuelven problemas diferentes, por eso utilizamos ambos.

## 6. Almacenamiento del WAR y adaptación a AWS Academy

Utilizamos un bucket S3 privado para almacenar el WAR. El nombre del bucket se genera con el prefijo del proyecto y el ID de la cuenta de AWS ("${project_name}-war-${account_id}"). El objeto se guarda en "app/catalogo-checkout-0.0.1-SNAPSHOT.war". Durante el desarrollo encontramos una restricción de AWS Academy relacionada con "s3:GetBucketObjectLockConfiguration", que impedía administrar el bucket con el recurso convencional de Terraform. Para resolverlo utilizamos AWS CLI, Python y el provider External, integrados en el módulo "s3".

El script "bucket_check.py" comprueba durante el plan si el bucket existe y consulta su etiqueta "TerraformGeneration". Si falta el bucket o la etiqueta, devuelve una nueva generación. Terraform utiliza este valor para ejecutar nuevamente el recurso "terraform_data.ensure_bucket", que crea el bucket si es necesario y guarda la etiqueta. El resto de los errores se informa en lugar de tratarse como si el bucket no existiera. Luego se configura el bloqueo del acceso público y se sube el WAR mediante "aws_s3_object". Utilizamos el hash del archivo para detectar cambios. No es necesario ejecutar el script manualmente: se ejecuta como parte del flujo de Terraform. Comprobamos que, después de eliminar el bucket durante un reset del laboratorio, el siguiente "apply" podía recuperarlo conservando el estado local y que un plan posterior no generaba cambios.

## 7. Monitoreo y centralización de logs

Utilizamos CloudWatch para monitorear la infraestructura. Además de las alarmas que genera la política de Auto Scaling, configuramos una alarma de "HealthyHostCount" que comprueba si hay menos de dos instancias saludables en el Target Group durante dos períodos de 60 segundos. No configuramos notificaciones por correo.

CloudWatch Agent se instala automáticamente en cada EC2 mediante User Data. Creamos tres grupos de logs con una retención de 7 días:

1. "/obligatorio-cloud/tomcat": logs de Catalina y localhost ("/var/log/tomcat10/catalina.*.log" y "localhost.*.log").
2. "/obligatorio-cloud/tomcat-access": solicitudes HTTP ("/var/log/tomcat10/localhost_access_log.*.txt").
3. "/obligatorio-cloud/application": logs del servicio "tomcat10.service" obtenidos de Journald, incluyendo los de la aplicación Java.

Los streams se identifican mediante el ID de la instancia, con sufijos "-catalina" y "-localhost" para los dos primeros tipos de registros de Tomcat. Esto permite consultar los logs de diferentes servidores desde un mismo lugar, incluso después de que una instancia haya sido reemplazada, mientras se conserven los registros.

## 8. Estructura del repositorio

Organizamos la infraestructura en ocho módulos de Terraform para separar responsabilidades y facilitar el mantenimiento:

1. "modules/networking": VPC, subredes, tablas de rutas, Internet Gateway y endpoint de S3.
2. "modules/security": Security Groups principales.
3. "modules/rds": base de datos PostgreSQL y respaldos.
4. "modules/s3": bucket, archivo WAR y script de comprobación del bucket.
5. "modules/vpc_endpoints": endpoints de interfaz y sus Security Groups.
6. "modules/ec2": Launch Template, User Data y grupos de logs.
7. "modules/alb": balanceador, Target Group, listener y alarma.
8. "modules/autoscaling": grupo de escalado y política de CPU.

En la raíz se encuentran "main.tf", que conecta los módulos; "variables.tf", que define las variables generales; "outputs.tf", que devuelve datos de los recursos; "providers.tf" y "versiones.tf", que configuran los providers; y "terraform.tfvars.example", que sirve de ejemplo para las variables del despliegue. El archivo ".terraform.lock.hcl" conserva las versiones seleccionadas de los providers. En "artifacts/" se encuentra el WAR utilizado.

## 9. Requisitos y dependencias

Para ejecutar el proyecto utilizamos un entorno Linux (Ubuntu en VirtualBox) y las siguientes herramientas:

1. Terraform (se utilizó la versión 1.17.2 durante el desarrollo).
2. Provider "hashicorp/aws".
3. Provider "hashicorp/external".
4. AWS CLI con las credenciales temporales vigentes.
5. Python 3, requerido por el script de S3.
6. Git, para clonar el repositorio.
7. Curl y Apache Benchmark, para realizar pruebas de la web.
8. Visual Studio Code, como editor opcional.

También se necesita un laboratorio de AWS Academy activo, acceso a dos zonas de disponibilidad y el perfil IAM "LabInstanceProfile" con los permisos necesarios. Se debe disponer de conexión a Internet desde el equipo administrador para acceder a las APIs de AWS e instalar los providers. Java y Tomcat no se instalan en el equipo administrador, sino en las EC2.

## 10. Instructivo de despliegue

### 10.1. Obtener el código

Clonar el repositorio de GitHub o descargarlo en formato ZIP. Si se utiliza Git:

```bash
git clone <URL_DEL_REPOSITORIO>
cd Obligatorio-cloud
```

Los comandos siguientes se ejecutan desde la carpeta que contiene "main.tf". Comprobar que el archivo WAR esté en "artifacts/".

### 10.2. Configurar AWS

Iniciar el laboratorio de AWS Academy y copiar las credenciales temporales desde AWS Details a la configuración local de AWS CLI, fuera del repositorio. Comprobar que sean válidas:

```bash
aws sts get-caller-identity
```

Si vencen las credenciales, es necesario renovarlas. Si aparece "Signature expired", comprobar la hora del equipo.

### 10.3. Configurar Terraform

Crear el archivo local de variables a partir del ejemplo:

```bash
cp terraform.tfvars.example terraform.tfvars
```

El ejemplo contiene la región "us-east-1", el nombre "obligatorio-cloud", el CIDR de la VPC y el mapa de subredes. Se pueden modificar estos valores según el entorno. Las variables generales de RDS incluyen la clase de instancia, el nombre de la base de datos, el almacenamiento y Multi-AZ. El tipo de EC2 y el objetivo de CPU se definen en las variables de sus respectivos módulos. Los límites del ASG se definen en "modules/autoscaling/main.tf".

### 10.4. Desplegar la infraestructura

Ejecutar los comandos en este orden:

```bash
terraform init
terraform validate
terraform plan
terraform apply
```

"init" descarga los providers, "validate" verifica la configuración, "plan" muestra los cambios previstos y "apply" crea o modifica los recursos. Revisar el plan antes de confirmar la ejecución. El estado de Terraform se mantiene localmente y no debe subirse a GitHub. Para administrar un despliegue existente se debe utilizar su estado correspondiente, ya que un clon nuevo sin estado no reconoce automáticamente los recursos que ya existen. Al finalizar el "apply", comprobar que las instancias hayan terminado de instalar la aplicación y estén saludables en el ALB.

### 10.5. Acceder a la web

Para obtener el DNS del balanceador:

```bash
terraform output -raw alb_dns_name
```

Copiar la dirección obtenida y abrirla en el navegador utilizando HTTP. El DNS puede cambiar si se recrea el ALB.

## 11. Outputs de Terraform

Mediante "terraform output" podemos consultar los datos de la infraestructura desplegada. Los principales son:

1. "vpc_id", "public_subnet_ids", "private_app_subnet_ids" y "private_db_subnet_ids": IDs de la red y las subredes.
2. "alb_security_group_id", "app_security_group_id" y "db_security_group_id": Security Groups principales.
3. "db_host", "db_port", "db_name" y "db_secret_arn": datos de conexión y referencia al secreto de RDS (no la contraseña).
4. "war_bucket_name", "war_object_key" y "war_object_arn": identificación del WAR en S3.
5. "s3_vpc_endpoint_id", "secretsmanager_endpoint_id" y "ssm_endpoint_ids": endpoints privados.
6. "app_launch_template_id", "alb_dns_name", "alb_target_group_arn" y "asg_name": datos de la capa de aplicación.

## 12. Validación de la infraestructura

Estos son algunos de los comandos que utilizamos para verificar el funcionamiento de la solución. Los ejemplos utilizan la región y el prefijo por defecto del proyecto.

Comprobar la respuesta HTTP de la web:

```bash
curl -s -o /dev/null -w 'HTTP: %{http_code}\n' \
  "http://$(terraform output -raw alb_dns_name)/"
```

Consultar el estado de las instancias en el Target Group:

```bash
aws elbv2 describe-target-health \
  --target-group-arn "$(terraform output -raw alb_target_group_arn)" \
  --query 'TargetHealthDescriptions[].{Instancia:Target.Id,Estado:TargetHealth.State}' \
  --output table
```

Consultar la capacidad y las instancias del ASG:

```bash
aws autoscaling describe-auto-scaling-groups \
  --auto-scaling-group-names obligatorio-cloud-asg \
  --query 'AutoScalingGroups[0].{Deseado:DesiredCapacity,Instancias:Instances[].{ID:InstanceId,Estado:LifecycleState,Salud:HealthStatus}}' \
  --output table --no-cli-pager
```

Consultar el WAR almacenado en S3:

```bash
aws s3 ls "s3://$(terraform output -raw war_bucket_name)/app/"
```

Consultar los logs de la aplicación:

```bash
aws logs tail /obligatorio-cloud/application --since 30m
```

Consultar RDS y los respaldos:

```bash
aws rds describe-db-instances \
  --db-instance-identifier obligatorio-cloud-postgres

aws rds describe-db-instance-automated-backups \
  --db-instance-identifier obligatorio-cloud-postgres
```

## 13. Pruebas realizadas y resultados

### 13.1. Tolerancia a fallas

Durante la actualización del Launch Template eliminamos las instancias antiguas de forma controlada, una por vez, sin reducir la capacidad deseada del ASG. Comprobamos que la web seguía funcionando con una sola instancia saludable y que el Auto Scaling Group creaba automáticamente una instancia de reemplazo.

Una vez finalizada la inicialización, ambas instancias volvieron a estar saludables en el Target Group. Esto permitió comprobar la disponibilidad y recuperación de la capa de aplicación ante la pérdida de una EC2. No simulamos la pérdida completa de una zona de disponibilidad.

### 13.2. Pruebas de carga

Utilizamos Apache Benchmark para simular picos de tráfico desde nuestra máquina virtual Ubuntu, realizando solicitudes HTTP a la página principal a través del ALB.

```bash
sudo apt install apache2-utils
ab -V
ab -n 100 -c 5 "http://$(terraform output -raw alb_dns_name)/"
```

El parámetro "-n" indica la cantidad máxima de solicitudes, "-c" la concurrencia, "-t" la duración máxima en segundos y "-k" permite reutilizar las conexiones HTTP.

Fuimos aumentando la carga progresivamente y obtuvimos los siguientes resultados:

1. 100 solicitudes, concurrencia 5: 15,81 solicitudes por segundo y 301 ms de latencia media.
2. 1.000 solicitudes, concurrencia 10: 32,51 solicitudes por segundo y 304 ms de latencia media.
3. 5.000 solicitudes, concurrencia 25: 80,26 solicitudes por segundo y 309 ms de latencia media.
4. 45.617 solicitudes en 300 segundos, concurrencia 50: 152,04 solicitudes por segundo y 328 ms de latencia media.
5. 85.967 solicitudes en 300 segundos, concurrencia 100: 286,49 solicitudes por segundo y 348 ms de latencia media.
6. 200.000 solicitudes en 332 segundos, concurrencia 100 y KeepAlive: 602,35 solicitudes por segundo y 166 ms de latencia media (percentil 95 de 194 ms).

En estas seis pruebas válidas se completaron 337.684 solicitudes, sin solicitudes fallidas reportadas por Apache Benchmark. Las pruebas se realizaron sobre la página principal, no sobre todos los flujos de compra. Con el objetivo del 60 % la CPU promedio se mantuvo baja (por ejemplo, 7,58 % en una medición posterior a la prueba con KeepAlive) y no se produjo el Scale Out.

### 13.3. Scale Out y Scale In

Como no alcanzamos el objetivo de CPU del 60 % con la carga generada, decidimos reducirlo temporalmente al 5 % en "modules/autoscaling/variables.tf" y aplicar el cambio mediante Terraform. No modificamos manualmente la capacidad del ASG.

Realizamos la siguiente prueba:

```bash
ab -k -t 900 -n 1000000 -c 100 "http://$(terraform output -raw alb_dns_name)/"
```

Mientras se generaba tráfico, consultamos el ASG cada 15 segundos desde otra terminal. Completamos 206.457 solicitudes sin fallos registrados, en aproximadamente 352 segundos y con una concurrencia de 100. El rendimiento fue de 585,96 solicitudes por segundo. El ASG aumentó la capacidad deseada de 2 a 4 instancias. Una vez detenida la prueba, la CPU disminuyó y el ASG redujo automáticamente la capacidad a dos instancias. De esta manera comprobamos tanto el Scale Out como el Scale In. Finalizada la prueba restauramos el objetivo de CPU al 60 % mediante Terraform. La prueba de escalado se realizó al 5 %, no al 60 % de la configuración definitiva.

### 13.4. RDS Multi-AZ y respaldos

Mediante AWS CLI comprobamos que RDS se encontraba en estado "available", con Multi-AZ habilitado, zona primaria "us-east-1a" y secundaria "us-east-1b". También verificamos que el almacenamiento estaba cifrado y que no había acceso público. Los respaldos automáticos estaban activos con retención de siete días. La ventana de restauración disponible al momento de la consulta era desde el 28 de noviembre de 2026 a las 22:09:56 UTC hasta el 29 de noviembre a las 03:11:49 UTC. Verificamos que existían puntos de restauración disponibles, pero no realizamos una restauración efectiva ni un failover forzado de RDS.

### 13.5. CloudWatch y Terraform

Comprobamos que las dos EC2 enviaban automáticamente registros a los tres grupos de CloudWatch. Encontramos ocho streams correspondientes a las dos instancias, además de un stream manual de prueba de permisos. También obtuvimos "No changes. Your infrastructure matches the configuration." después de recuperar el bucket S3 y después de incorporar CloudWatch Agent. Esto permitió verificar la idempotencia de Terraform durante el desarrollo. No realizamos un nuevo reset integral de la versión definitiva, ya que la infraestructura debe estar desplegada al momento de la defensa.

## 14. Diagnóstico de problemas frecuentes

1. Credenciales vencidas: renovar las credenciales del laboratorio y comprobarlas con "aws sts get-caller-identity".
2. Error "Signature expired": revisar la fecha y hora del sistema.
3. Error "NoSuchBucket": comprobar el estado de Terraform y la ejecución del script de S3 antes de volver a aplicar.


## 15. Referencias

1. Letra del obligatorio.
2. Materiales disponibles en Aulas.
3. [Documentación de Terraform](https://developer.hashicorp.com/terraform/docs).
4. [Provider de AWS para Terraform](https://registry.terraform.io/providers/hashicorp/aws/latest/docs).
5. [EC2 Auto Scaling](https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-scaling-target-tracking.html).
6. [Health Checks del ALB](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html).
7. [RDS Multi-AZ](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html) y [respaldos automáticos](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html).
8. [VPC Endpoints](https://docs.aws.amazon.com/vpc/latest/privatelink/what-is-privatelink.html).
9. [CloudWatch Agent](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Install-CloudWatch-Agent.html).
10. [Apache Benchmark](https://httpd.apache.org/docs/2.4/programs/ab.html).


