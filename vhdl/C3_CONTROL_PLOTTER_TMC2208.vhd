library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

-- Coordinacion de comandos, limites y posicion comandada.
-- La interpolacion DDA, los dos generadores STEP, PWM servo y punzon
-- estan en C4, C5, C6, C7 y C9 respectivamente.
-- Protocolo SIN CAMBIOS: A5 CMD XH XL YH YL ZH ZL RATE XOR.
entity C3_CONTROL_PLOTTER_TMC2208 is
 generic (CLOCK_HZ : positive := 50000000;
          MAX_PASOS_X : positive := 20000;
          MAX_PASOS_Y : positive := 20000;
          ANCHO_PASO_US : positive := 5;
          PASOS_RAMPA : positive := 80;
          ACEL_PASOS_S2 : positive := 12000;
          MAX_PUNZON_MS : positive := 1500);
 port (reloj,reinicio_i,orden_valida,error_verificacion : in std_logic;
       orden : in std_logic_vector(7 downto 0);
       dx,dy,dz : in signed(15 downto 0);
       velocidad : in std_logic_vector(7 downto 0);
       paso_x,dir_x,hab_x_n : out std_logic;
       paso_y,dir_y,hab_y_n : out std_logic;
       servo_pwm,activar_punzon,led_enable,led_ocupado_i,respuesta_valida : out std_logic;
       codigo_respuesta : out std_logic_vector(7 downto 0));
end C3_CONTROL_PLOTTER_TMC2208;

architecture Estructural of C3_CONTROL_PLOTTER_TMC2208 is
 constant ESPERA_SERVO_CICLOS : positive := CLOCK_HZ/5;
 type tipo_estado is (LISTO,MOVIENDO,PUNZONANDO);
 signal estado : tipo_estado := LISTO;
 signal reg_enable,origen_definido : std_logic := '0';
 signal posicion_x,posicion_y : integer range -100000000 to 100000000 := 0;
 signal mov_x,mov_y : signed(15 downto 0) := (others=>'0');
 signal vel_mov : std_logic_vector(7 downto 0) := (others=>'0');
 signal inicio_mov,cancelar_mov,ocupado_mov,fin_mov : std_logic := '0';
 signal arrancar_mov,detener_mov,puede_cargar : std_logic := '0';
 constant CAP_COLA : positive := 64;
 type arreglo_pasos is array(0 to CAP_COLA-1) of signed(15 downto 0);
 type arreglo_vel is array(0 to CAP_COLA-1) of std_logic_vector(7 downto 0);
 signal cola_x,cola_y : arreglo_pasos := (others=>(others=>'0'));
 signal cola_vel : arreglo_vel := (others=>(others=>'0'));
 signal indice_entrada,indice_salida : integer range 0 to CAP_COLA-1 := 0;
 signal cantidad_cola : integer range 0 to CAP_COLA := 0;
 signal espera_despacho : integer range 0 to 2 := 0;
 signal modo_cola,esperando_fin : std_logic := '0';
 signal destino_x,destino_y : integer range -100000000 to 100000000 := 0;
 signal tic_x,tic_y,dir_x_int,dir_y_int : std_logic := '0';
 signal inicio_punzon,cancelar_punzon,ocupado_punzon,listo_punzon,fin_punzon : std_logic := '0';
 signal duracion_punzon : integer range 0 to MAX_PUNZON_MS := 0;
 signal posicion_servo : integer range 0 to 180 := 90;
 signal servo_activo : std_logic := '0';
 signal espera_servo : integer range 0 to ESPERA_SERVO_CICLOS := 0;
 signal resp_val : std_logic := '0';
 signal cod_resp : std_logic_vector(7 downto 0) := x"00";
begin
 C4_DDA : entity work.C4_INTERPOLADOR_DDA
  generic map(CLOCK_HZ=>CLOCK_HZ,ANCHO_PASO_US=>ANCHO_PASO_US,
              PASOS_RAMPA=>PASOS_RAMPA,ACEL_PASOS_S2=>ACEL_PASOS_S2)
  port map(reloj=>reloj,reinicio_i=>reinicio_i,cargar=>inicio_mov,
           arrancar=>arrancar_mov,detener=>detener_mov,cancelar=>cancelar_mov,
           puede_cargar=>puede_cargar,
           dx=>mov_x,dy=>mov_y,velocidad=>vel_mov,
           pulso_x=>tic_x,pulso_y=>tic_y,sentido_x=>dir_x_int,sentido_y=>dir_y_int,
           ocupado=>ocupado_mov,terminado=>fin_mov);
 C5_MOTOR_X : entity work.C5_CONTROL_MOTOR_X
  generic map(CLOCK_HZ=>CLOCK_HZ,ANCHO_PASO_US=>ANCHO_PASO_US)
  port map(reloj=>reloj,reinicio_i=>reinicio_i,enable=>reg_enable,pulso_paso=>tic_x,sentido=>dir_x_int,
           salida_paso=>paso_x,salida_sentido=>dir_x,salida_enable_n=>hab_x_n);
 C6_MOTOR_Y : entity work.C6_CONTROL_MOTOR_Y
  generic map(CLOCK_HZ=>CLOCK_HZ,ANCHO_PASO_US=>ANCHO_PASO_US)
  port map(reloj=>reloj,reinicio_i=>reinicio_i,enable=>reg_enable,pulso_paso=>tic_y,sentido=>dir_y_int,
           salida_paso=>paso_y,salida_sentido=>dir_y,salida_enable_n=>hab_y_n);
 C7_SERVO : entity work.C7_CONTROL_SERVO
  generic map(CLOCK_HZ=>CLOCK_HZ)
  port map(reloj=>reloj,reinicio_i=>reinicio_i,activo=>servo_activo,angulo=>posicion_servo,
           salida_pwm=>servo_pwm);
 C9_PUNZON : entity work.C9_CONTROL_PUNZON
  generic map(CLOCK_HZ=>CLOCK_HZ,MAX_PUNZON_MS=>MAX_PUNZON_MS)
  port map(reloj=>reloj,reinicio_i=>reinicio_i,INICIO_TX=>inicio_punzon,cancelar=>cancelar_punzon,
           duration_ms=>duracion_punzon,salida_punzon=>activar_punzon,
           ocupado=>ocupado_punzon,LISTO=>listo_punzon,terminado=>fin_punzon);
 led_enable <= reg_enable;
 led_ocupado_i <= '0' when estado=LISTO else '1';
 respuesta_valida <= resp_val; codigo_respuesta <= cod_resp;

 -- Comandos de V6:
 -- 0C agrega segmento a FIFO y responde al recibirlo (no al ejecutarlo).
 -- 0E empieza la cola; 0D espera el fin y devuelve la confirmacion global.
 -- 01 y 07 siguen siendo movimientos individuales bloqueantes (legado).
 process(reloj)
  variable mx,my,siguiente_x,siguiente_y : integer;
  variable cant,entrada,salida : integer;
 begin
  if rising_edge(reloj) then
   resp_val<='0';inicio_mov<='0';arrancar_mov<='0';detener_mov<='0';
   cancelar_mov<='0';inicio_punzon<='0';cancelar_punzon<='0';
   cant:=cantidad_cola; entrada:=indice_entrada; salida:=indice_salida;
   if reinicio_i='1' then
    estado<=LISTO;reg_enable<='0';origen_definido<='0';
    posicion_x<=0;posicion_y<=0;destino_x<=0;destino_y<=0;
    mov_x<=(others=>'0');mov_y<=(others=>'0');vel_mov<=(others=>'0');
    duracion_punzon<=0;posicion_servo<=90;servo_activo<='0';espera_servo<=0;
    modo_cola<='0';esperando_fin<='0';indice_entrada<=0;indice_salida<=0;
    cantidad_cola<=0;espera_despacho<=0;
   else
    if espera_servo>0 then espera_servo<=espera_servo-1;end if;
    if espera_despacho>0 then espera_despacho<=espera_despacho-1;end if;

    -- Alimentacion continua al interpolador. El retardo de 2 ciclos
    -- impide enviar dos cargas antes de que cambie puede_cargar.
    if modo_cola='1' and cant>0 and puede_cargar='1' and espera_despacho=0 then
     mov_x<=cola_x(salida);mov_y<=cola_y(salida);vel_mov<=cola_vel(salida);
     inicio_mov<='1';espera_despacho<=2;
     if salida=CAP_COLA-1 then salida:=0;else salida:=salida+1;end if;
     cant:=cant-1;
    end if;

    if error_verificacion='1' then
     resp_val<='1';cod_resp<=x"E1";
    elsif orden_valida='1' and orden=x"04" then
     reg_enable<='0';origen_definido<='0';estado<=LISTO;
     cancelar_mov<='1';cancelar_punzon<='1';
     modo_cola<='0';esperando_fin<='0';detener_mov<='1';
     cant:=0;entrada:=0;salida:=0;espera_despacho<=0;
     resp_val<='1';cod_resp<=x"00";
    elsif orden_valida='1' and orden=x"05" then
     if estado/=LISTO or modo_cola='1' then cod_resp<=x"E5";
     else cod_resp<=x"00";end if;
     origen_definido<='0';estado<=LISTO;
     cancelar_mov<='1';cancelar_punzon<='1';
     modo_cola<='0';esperando_fin<='0';detener_mov<='1';
     cant:=0;entrada:=0;salida:=0;espera_despacho<=0;
     resp_val<='1';
    elsif orden_valida='1' and orden=x"0C" then
     -- Los segmentos se aceptan durante la ejecucion, siempre que
     -- quede espacio en la cola y no se haya solicitado finalizar.
     mx:=to_integer(dx);my:=to_integer(dy);
     siguiente_x:=destino_x+mx;siguiente_y:=destino_y+my;
     resp_val<='1';
     if estado/=LISTO or esperando_fin='1' then cod_resp<=x"E6";
     elsif reg_enable='0' or origen_definido='0' then cod_resp<=x"E2";
     elsif dz/=to_signed(0,16) or (mx=0 and my=0) then cod_resp<=x"E3";
     elsif siguiente_x<0 or siguiente_x>MAX_PASOS_X or
           siguiente_y<0 or siguiente_y>MAX_PASOS_Y then cod_resp<=x"E4";
     elsif cant=CAP_COLA then cod_resp<=x"E9";
     else
      cola_x(entrada)<=dx;cola_y(entrada)<=dy;cola_vel(entrada)<=velocidad;
      if entrada=CAP_COLA-1 then entrada:=0;else entrada:=entrada+1;end if;
      cant:=cant+1;destino_x<=siguiente_x;destino_y<=siguiente_y;
      cod_resp<=x"00";
     end if;
    elsif orden_valida='1' and orden=x"0E" then
     resp_val<='1';
     if estado/=LISTO or esperando_fin='1' then cod_resp<=x"E6";
     elsif reg_enable='0' or origen_definido='0' then cod_resp<=x"E2";
     elsif cant=0 and modo_cola='0' then cod_resp<=x"E3";
     else modo_cola<='1';arrancar_mov<='1';cod_resp<=x"00";end if;
    elsif orden_valida='1' and orden=x"0D" then
     -- Respuesta diferida: barrera de sincronizacion con Python.
     if modo_cola='0' then resp_val<='1';cod_resp<=x"E3";
     elsif esperando_fin='1' then resp_val<='1';cod_resp<=x"E6";
     else esperando_fin<='1';end if;
    elsif orden_valida='1' and (estado/=LISTO or modo_cola='1' or cant>0) then
     resp_val<='1';cod_resp<=x"E6";
    else
     case estado is
      when LISTO =>
       if orden_valida='1' then
        case orden is
         when x"03" =>
          reg_enable<='1';resp_val<='1';cod_resp<=x"00";
         when x"06" =>
          resp_val<='1';
          if reg_enable='0' then cod_resp<=x"E2";
          elsif origen_definido='0' then cod_resp<=x"E8";
          else cod_resp<=x"00";end if;
         when x"02" =>
          posicion_x<=0;posicion_y<=0;destino_x<=0;destino_y<=0;
          origen_definido<='1';resp_val<='1';cod_resp<=x"00";
         when x"01" | x"07" =>
          mx:=to_integer(dx);my:=to_integer(dy);
          siguiente_x:=posicion_x+mx;siguiente_y:=posicion_y+my;
          if reg_enable='0' or (orden=x"01" and origen_definido='0') then
           resp_val<='1';cod_resp<=x"E2";
          elsif dz/=to_signed(0,16) then
           resp_val<='1';cod_resp<=x"E3";
          elsif orden=x"01" and
            (siguiente_x<0 or siguiente_x>MAX_PASOS_X or
             siguiente_y<0 or siguiente_y>MAX_PASOS_Y) then
           resp_val<='1';cod_resp<=x"E4";
          elsif mx=0 and my=0 then
           resp_val<='1';cod_resp<=x"00";
          else
           mov_x<=dx;mov_y<=dy;vel_mov<=velocidad;
           inicio_mov<='1';arrancar_mov<='1';estado<=MOVIENDO;
          end if;
         when x"08" =>
          mx:=to_integer(dx);
          if mx<0 or mx>180 or dy/=to_signed(0,16) then
           resp_val<='1';cod_resp<=x"E3";
          else
           posicion_servo<=mx;servo_activo<='1';espera_servo<=ESPERA_SERVO_CICLOS;
           resp_val<='1';cod_resp<=x"00";
          end if;
         when x"0B" =>
          servo_activo<='0';resp_val<='1';cod_resp<=x"00";
         when x"09" =>
          mx:=to_integer(dx);
          if mx<1 or mx>MAX_PUNZON_MS then
           resp_val<='1';cod_resp<=x"E3";
          elsif espera_servo>0 or listo_punzon='0' then
           resp_val<='1';cod_resp<=x"E7";
          else
           duracion_punzon<=mx;inicio_punzon<='1';estado<=PUNZONANDO;
          end if;
         when others =>resp_val<='1';cod_resp<=x"E0";
        end case;
       end if;
      when MOVIENDO =>
       if fin_mov='1' then
        posicion_x<=posicion_x+to_integer(mov_x);
        posicion_y<=posicion_y+to_integer(mov_y);
        destino_x<=posicion_x+to_integer(mov_x);
        destino_y<=posicion_y+to_integer(mov_y);
        detener_mov<='1';estado<=LISTO;resp_val<='1';cod_resp<=x"00";
       end if;
      when PUNZONANDO =>
       if fin_punzon='1' then estado<=LISTO;resp_val<='1';cod_resp<=x"00";end if;
     end case;
    end if;

    if esperando_fin='1' and cant=0 and ocupado_mov='0' and
       espera_despacho=0 and inicio_mov='0' then
     -- La posicion solo se confirma cuando TODOS los tramos finalizaron.
     posicion_x<=destino_x;posicion_y<=destino_y;
     modo_cola<='0';esperando_fin<='0';detener_mov<='1';
     resp_val<='1';cod_resp<=x"00";
    end if;
    cantidad_cola<=cant;indice_entrada<=entrada;indice_salida<=salida;
   end if;
  end if;
 end process;
end Estructural;
