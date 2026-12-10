library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

-- V6: DDA entero XY + planificador trapezoidal por aceleracion fisica.
-- El reloj de 50 MHz es unico. Los eventos STEP son enables de UN ciclo.
-- Incluye un segmento de anticipacion para enlazar tramos compatibles.
entity C4_INTERPOLADOR_DDA is
 generic (CLOCK_HZ : positive := 50000000;
          ANCHO_PASO_US : positive := 5;
          PASOS_RAMPA : positive := 80; -- Conservado por compatibilidad; no se usa en V6.
          ACEL_PASOS_S2 : positive := 12000;
          FRECUENCIA_INICIAL : positive := 200);
 port (reloj, reinicio_i, cancelar : in std_logic;
       cargar, arrancar, detener : in std_logic;
       dx,dy : in signed(15 downto 0);
       velocidad : in std_logic_vector(7 downto 0);
       puede_cargar : out std_logic;
       pulso_x,pulso_y,sentido_x,sentido_y : out std_logic;
       ocupado,terminado : out std_logic);
end C4_INTERPOLADOR_DDA;

architecture RTL of C4_INTERPOLADOR_DDA is
 constant FREC_MAX : integer := 8000;
 constant TICKS_MS : positive := CLOCK_HZ/1000;
 constant INCREMENTO_MS : positive := (ACEL_PASOS_S2+999)/1000;
 constant ESTAB_DIR : positive := CLOCK_HZ/500000; -- 2 microsegundos
 constant ESPERAR_STEP : positive := (CLOCK_HZ/1000000)*ANCHO_PASO_US+ESTAB_DIR;
 type tipo_estado is (LIBRE, PREPARAR_DIR, ESPERAR_STEP_ANT, EN_MARCHA, ESPERAR_FIN);
 signal estado : tipo_estado := LIBRE;
 signal habilitar_cola, proximo_valido : std_logic := '0';
 signal prox_dx,prox_dy : signed(15 downto 0) := (others=>'0');
 signal prox_vel : std_logic_vector(7 downto 0) := (others=>'0');
 signal dir_x_int,dir_y_int,tic_x,tic_y,fin_int : std_logic := '0';
 signal dir_x_siguiente,dir_y_siguiente : std_logic := '0';
 signal segmento_dx,segmento_dy : signed(15 downto 0) := (others=>'0');
 signal abs_x,abs_y,total,emitidos : integer range 0 to 32768 := 0;
 signal error_x,error_y : integer range 0 to 65536 := 0;
 signal objetivo_hz : integer range 200 to 8000 := 200;
 signal frecuencia_hz : integer range 200 to 8000 := 200;
 signal fase : integer range 0 to CLOCK_HZ-1 := 0;
 signal contador_ms : integer range 0 to TICKS_MS-1 := 0;
 signal contador_dir : integer range 0 to ESPERAR_STEP := 0;
 function vel_nivel(v:std_logic_vector(7 downto 0)) return integer is
 begin
  case to_integer(unsigned(v)) is
   when 0 => return 200;
   when 1 => return 400;
   when 2 => return 800;
   when 3 => return 1600;
   when 4 => return 3200;
   when 5 => return 4800;
   when 6 => return 6400;
   when others => return 8000;
  end case;
 end function;
 -- Factor de esquina conservador; calcula productos con numeros reducidos
 -- para evitar desbordamiento signed de 32 bits (sin DSP/division variable).
 function velocidad_esquina(ax,ay,bx,by,limite : integer) return integer is
  variable p,q,r,s,cruz,punto : integer;
 begin
  if abs(ax)>16383 or abs(ay)>16383 then
   p:=ax/2;q:=ay/2;
  else p:=ax;q:=ay;end if;
  if abs(bx)>16383 or abs(by)>16383 then
   r:=bx/2;s:=by/2;
  else r:=bx;s:=by;end if;
  cruz:=abs(p*s-q*r); punto:=p*r+q*s;
  if punto<=0 then return 200;
  elsif cruz=0 then return limite;
  elsif cruz<=punto/8 then return limite*3/4;
  elsif cruz<=punto/2 then return limite/2;
  else return 400; end if;
 end function;
begin
 assert CLOCK_HZ>=1000000 report "CLOCK_HZ debe ser al menos 1 MHz" severity failure;
 assert ACEL_PASOS_S2<=30000 report "ACEL_PASOS_S2 debe ser <= 30000 por rango entero" severity failure;
 assert FRECUENCIA_INICIAL=200 report "En V6 FRECUENCIA_INICIAL debe ser 200" severity failure;
 puede_cargar <= not proximo_valido;
 ocupado <= '1' when estado/=LIBRE or proximo_valido='1' else '0';
 terminado <= fin_int;
 sentido_x <= dir_x_int; sentido_y <= dir_y_int;
 pulso_x <= tic_x; pulso_y <= tic_y;

 process(reloj)
  variable mx,my,mayor,nx,ny,restantes,salida_hz,deseada : integer;
  variable freno_2a : integer;
 begin
  if rising_edge(reloj) then
   tic_x<='0'; tic_y<='0'; fin_int<='0';
   if reinicio_i='1' or cancelar='1' then
    estado<=LIBRE; habilitar_cola<='0'; proximo_valido<='0';
    dir_x_int<='0';dir_y_int<='0';
    dir_x_siguiente<='0';dir_y_siguiente<='0';
    abs_x<=0;abs_y<=0;total<=0;emitidos<=0;
    error_x<=0;error_y<=0;
    fase<=0;frecuencia_hz<=200;objetivo_hz<=200;
    contador_ms<=0;contador_dir<=0;
   else
    if arrancar='1' then habilitar_cola<='1'; end if;
    if detener='1' then habilitar_cola<='0'; end if;
    -- C3 solo carga cuando puede_cargar='1'. Nunca se pisa un segmento.
    if cargar='1' and proximo_valido='0' then
     prox_dx<=dx;prox_dy<=dy;prox_vel<=velocidad;proximo_valido<='1';
    end if;
    case estado is
     when LIBRE =>
      if proximo_valido='1' and habilitar_cola='1' then
       mx:=to_integer(prox_dx);my:=to_integer(prox_dy);
       mayor:=abs(mx);if abs(my)>mayor then mayor:=abs(my);end if;
       segmento_dx<=prox_dx;segmento_dy<=prox_dy;
       abs_x<=abs(mx);abs_y<=abs(my);total<=mayor;emitidos<=0;
       error_x<=0;error_y<=0;
       if mx<0 then dir_x_int<='0';else dir_x_int<='1';end if;
       if my<0 then dir_y_int<='0';else dir_y_int<='1';end if;
       objetivo_hz<=vel_nivel(prox_vel);
       frecuencia_hz<=200;fase<=0;contador_ms<=0;
       proximo_valido<='0';
       if mayor=0 then fin_int<='1';
       else contador_dir<=ESTAB_DIR;estado<=PREPARAR_DIR;end if;
      end if;
     when PREPARAR_DIR =>
      if contador_dir=0 then estado<=EN_MARCHA;
      else contador_dir<=contador_dir-1;end if;
     when ESPERAR_STEP_ANT =>
      -- Mantener DIR antiguo durante el ultimo pulso STEP anterior.
      if contador_dir=0 then
       dir_x_int<=dir_x_siguiente;dir_y_int<=dir_y_siguiente;
       contador_dir<=ESTAB_DIR;estado<=PREPARAR_DIR;
      else contador_dir<=contador_dir-1;end if;
     when ESPERAR_FIN =>
      if contador_dir=0 then estado<=LIBRE;fin_int<='1';
      else contador_dir<=contador_dir-1;end if;
     when EN_MARCHA =>
      -- Rampa en Hz/s; actualiza cada 1 ms, sin divisor variable sintetizado.
      if proximo_valido='1' then
       salida_hz:=velocidad_esquina(to_integer(segmento_dx),to_integer(segmento_dy),
                     to_integer(prox_dx),to_integer(prox_dy),
                     vel_nivel(prox_vel));
       if salida_hz>objetivo_hz then salida_hz:=objetivo_hz;end if;
       if salida_hz<200 then salida_hz:=200;end if;
      else salida_hz:=200;end if;
      restantes:=total-emitidos;
      freno_2a:=2*ACEL_PASOS_S2;
      -- d_freno = (v^2-v_salida^2)/(2*a). Comparacion sin raiz cuadrada.
      if frecuencia_hz>salida_hz and
        restantes*freno_2a <= frecuencia_hz*frecuencia_hz-salida_hz*salida_hz then
       deseada:=salida_hz;
      else deseada:=objetivo_hz;end if;
      if contador_ms=TICKS_MS-1 then
       contador_ms<=0;
       if frecuencia_hz<deseada then
        if frecuencia_hz+INCREMENTO_MS<deseada then
         frecuencia_hz<=frecuencia_hz+INCREMENTO_MS;
        else frecuencia_hz<=deseada;end if;
       elsif frecuencia_hz>deseada then
        if frecuencia_hz-INCREMENTO_MS>deseada then
         frecuencia_hz<=frecuencia_hz-INCREMENTO_MS;
        else frecuencia_hz<=deseada;end if;
       end if;
      else contador_ms<=contador_ms+1;end if;
      if fase+frecuencia_hz>=CLOCK_HZ then
       fase<=fase+frecuencia_hz-CLOCK_HZ;
       nx:=error_x+abs_x;ny:=error_y+abs_y;
       if nx>=total then tic_x<='1';error_x<=nx-total;
       else error_x<=nx;end if;
       if ny>=total then tic_y<='1';error_y<=ny-total;
       else error_y<=ny;end if;
       if emitidos+1=total then
        if proximo_valido='1' then
         -- Enlace de segmentos sin volver a 200 Hz ni crear un reloj nuevo.
         mx:=to_integer(prox_dx);my:=to_integer(prox_dy);
         mayor:=abs(mx);if abs(my)>mayor then mayor:=abs(my);end if;
         segmento_dx<=prox_dx;segmento_dy<=prox_dy;
         abs_x<=abs(mx);abs_y<=abs(my);total<=mayor;emitidos<=0;
         error_x<=0;error_y<=0;
         objetivo_hz<=vel_nivel(prox_vel);
         proximo_valido<='0';
         if mx<0 then dir_x_siguiente<='0';else dir_x_siguiente<='1';end if;
         if my<0 then dir_y_siguiente<='0';else dir_y_siguiente<='1';end if;
         if mayor=0 then estado<=LIBRE;
         elsif ((mx<0) and dir_x_int='1') or ((mx>=0) and dir_x_int='0') or
               ((my<0) and dir_y_int='1') or ((my>=0) and dir_y_int='0') then
          -- DIR no cambia hasta que el ultimo STEP termine su HIGH.
          contador_dir<=ESPERAR_STEP;estado<=ESPERAR_STEP_ANT;
         end if;
        else
         estado<=ESPERAR_FIN;contador_dir<=ESPERAR_STEP;
         frecuencia_hz<=200;contador_ms<=0;fase<=0;
        end if;
       else emitidos<=emitidos+1;end if;
      else fase<=fase+frecuencia_hz;end if;
    end case;
   end if;
  end if;
 end process;
end RTL;
