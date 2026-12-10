library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

-- AVANXE Spartan-6. Fuente UART seleccionada por switch S3.
-- No cambiar S3 con una orden en vuelo ni durante movimiento.
entity TOP_PLOTTER_CNC is
 generic (CLOCK_HZ : positive := 50000000; BAUD : positive := 115200;
          BAUD_BT : positive := 9600;
          MAX_PASOS_X : positive := 20000;
          MAX_PASOS_Y : positive := 20000;
          ACEL_PASOS_S2 : positive := 12000;
          MAX_PUNZON_MS : positive := 1500);
 port (clock_50mhz, reinicio : in std_logic;
       uart_rx : in std_logic; uart_tx : out std_logic;
       bt_rx : in std_logic; bt_tx : out std_logic;
       sel_bluetooth : in std_logic;
       boton_grabar_n, boton_detener_n, boton_imprimir_n : in std_logic;
       paso_x, dir_x, hab_x_n : out std_logic;
       paso_y, dir_y, hab_y_n : out std_logic;
       servo_pwm, activar_punzon : out std_logic;
       led_ocupado, led_enable_ext : out std_logic);
end TOP_PLOTTER_CNC;
architecture Estructural of TOP_PLOTTER_CNC is
 signal dato_usb,dato_bt,dato_seleccionado : std_logic_vector(7 downto 0);
 signal usb_valido,bt_valido,rx_sel_valido,comando_valido,error_checksum : std_logic;
 signal comando, velocidad_orden : std_logic_vector(7 downto 0);
 signal dx,dy,dz : signed(15 downto 0);
 signal sel_meta,sel_sinc,sel_anterior : std_logic := '0';
 signal cambio_fuente,reinicio_interprete : std_logic;
 signal origen_respuesta : std_logic := '0';
 signal respuesta_lista,respuesta_usb,respuesta_bt : std_logic;
 signal codigo_recibido : std_logic_vector(7 downto 0);
 -- Eventos de pulsadores: 5A B1 (grabar), 5A B2 (detener), 5A B3 (imprimir).
 -- Arbitraje de respuestas del controlador con eventos; mismas UART existentes.
 signal tecla_grabar,tecla_detener,tecla_imprimir : std_logic;
 signal teclas_pendientes : std_logic_vector(2 downto 0) := (others=>'0');
 signal cmd_pendiente : std_logic := '0';
 constant SILENCIO_CICLOS : positive := CLOCK_HZ/50; -- 20 ms sin datos RX
 signal silencio_uart : integer range 0 to SILENCIO_CICLOS := 0;
 signal tx_usb_ocupada,tx_bt_ocupada : std_logic;
 type estado_evento_t is (EVENTO_LIBRE, EVENTO_PULSO, EVENTO_ESPERA_OCUPADO, EVENTO_ESPERA_FIN);
 signal estado_evento : estado_evento_t := EVENTO_LIBRE;
 signal evento_codigo : std_logic_vector(7 downto 0) := x"B1";
 signal evento_origen : std_logic := '0';
 signal evento_valido,transmisor_libre : std_logic;
 signal codigo_usb,codigo_bt : std_logic_vector(7 downto 0);
begin
 process(clock_50mhz) begin
  if rising_edge(clock_50mhz) then
   if reinicio = '1' then
    sel_meta <= '0'; sel_sinc <= '0'; sel_anterior <= '0';
   else
    sel_meta <= sel_bluetooth;
    sel_sinc <= sel_meta;
    sel_anterior <= sel_sinc;
   end if;
  end if;
 end process;
 cambio_fuente <= sel_sinc xor sel_anterior;
 reinicio_interprete <= reinicio or cambio_fuente;
 dato_seleccionado <= dato_bt when sel_sinc = '1' else dato_usb;
 rx_sel_valido <= bt_valido when sel_sinc = '1' else usb_valido;
 C10_GRABAR : entity work.C10_BOTON_EVENTO
 generic map(CLOCK_HZ=>CLOCK_HZ)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio,boton_n=>boton_grabar_n,pulsacion=>tecla_grabar);
 C10_DETENER : entity work.C10_BOTON_EVENTO
 generic map(CLOCK_HZ=>CLOCK_HZ)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio,boton_n=>boton_detener_n,pulsacion=>tecla_detener);
 C10_IMPRIMIR : entity work.C10_BOTON_EVENTO
 generic map(CLOCK_HZ=>CLOCK_HZ)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio,boton_n=>boton_imprimir_n,pulsacion=>tecla_imprimir);
 -- Acumula una pulsacion pendiente por boton, con prioridad al detener audio.
 -- La FSM no interrumpe respuestas FPGA; transmite eventos al estar libre el enlace.
 transmisor_libre <= not tx_usb_ocupada when sel_sinc='0' else not tx_bt_ocupada;
 evento_valido <= '1' when estado_evento=EVENTO_PULSO else '0';
 process(clock_50mhz)
 variable proximo : std_logic_vector(2 downto 0);
 begin
  if rising_edge(clock_50mhz) then
   if reinicio='1' then
    teclas_pendientes <= (others=>'0');
    cmd_pendiente <= '0';
    silencio_uart<=0;
    estado_evento <= EVENTO_LIBRE;
    evento_origen<='0';evento_codigo<=x"B1";
   else
    if rx_sel_valido='1' then silencio_uart<=0;
    elsif silencio_uart<SILENCIO_CICLOS then silencio_uart<=silencio_uart+1;end if;
    proximo := teclas_pendientes;
    if tecla_grabar='1' then proximo(0):='1';end if;
    if tecla_detener='1' then proximo(1):='1';end if;
    if tecla_imprimir='1' then proximo(2):='1';end if;
    if comando_valido='1' or error_checksum='1' then cmd_pendiente<='1';end if;
    if respuesta_lista='1' then cmd_pendiente<='0';end if;
    case estado_evento is
     when EVENTO_LIBRE =>
      if proximo/="000" and cmd_pendiente='0' and
         comando_valido='0' and error_checksum='0' and respuesta_lista='0' and
         silencio_uart=SILENCIO_CICLOS and
         tx_usb_ocupada='0' and tx_bt_ocupada='0' and rx_sel_valido='0' then
       if proximo(1)='1' then
        evento_codigo<=x"B2";proximo(1):='0';
       elsif proximo(0)='1' then
        evento_codigo<=x"B1";proximo(0):='0';
       else
        evento_codigo<=x"B3";proximo(2):='0';
       end if;
       evento_origen<=sel_sinc;
       estado_evento<=EVENTO_PULSO;
      end if;
     when EVENTO_PULSO => estado_evento<=EVENTO_ESPERA_OCUPADO;
     when EVENTO_ESPERA_OCUPADO =>
      if (evento_origen='0' and tx_usb_ocupada='1') or
         (evento_origen='1' and tx_bt_ocupada='1') then
       estado_evento<=EVENTO_ESPERA_FIN;
      end if;
     when EVENTO_ESPERA_FIN =>
      if (evento_origen='0' and tx_usb_ocupada='0') or
         (evento_origen='1' and tx_bt_ocupada='0') then
       estado_evento<=EVENTO_LIBRE;
      end if;
    end case;
    teclas_pendientes<=proximo;
   end if;
  end if;
 end process;
 C1_USB_RX : entity work.C1_RECEPCION_UART
 generic map(CLOCK_HZ=>CLOCK_HZ,BAUD=>BAUD)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio_interprete,rx=>uart_rx,
          dato_salida=>dato_usb,dato_valido=>usb_valido);
 C1_BT_RX : entity work.C1_RECEPCION_UART
 generic map(CLOCK_HZ=>CLOCK_HZ,BAUD=>BAUD_BT)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio_interprete,rx=>bt_rx,
          dato_salida=>dato_bt,dato_valido=>bt_valido);
 C2_INTERPRETE : entity work.C2_INTERPRETE_COMANDOS
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio_interprete,dato_rx=>dato_seleccionado,dato_rx_valido=>rx_sel_valido,
          orden_valida=>comando_valido,error_verificacion=>error_checksum,
          orden=>comando,dx=>dx,dy=>dy,dz=>dz,velocidad=>velocidad_orden);
 process(clock_50mhz) begin
  if rising_edge(clock_50mhz) then
   if reinicio = '1' then origen_respuesta <= '0';
   elsif comando_valido = '1' or error_checksum = '1' then
    origen_respuesta <= sel_sinc;
   end if;
  end if;
 end process;
 C3_CONTROL : entity work.C3_CONTROL_PLOTTER_TMC2208
 generic map(CLOCK_HZ=>CLOCK_HZ,MAX_PASOS_X=>MAX_PASOS_X,
             MAX_PASOS_Y=>MAX_PASOS_Y,ACEL_PASOS_S2=>ACEL_PASOS_S2,
             MAX_PUNZON_MS=>MAX_PUNZON_MS)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio,orden_valida=>comando_valido,
          error_verificacion=>error_checksum,orden=>comando,
          dx=>dx,dy=>dy,dz=>dz,velocidad=>velocidad_orden,
          paso_x=>paso_x,dir_x=>dir_x,hab_x_n=>hab_x_n,
          paso_y=>paso_y,dir_y=>dir_y,hab_y_n=>hab_y_n,
          servo_pwm=>servo_pwm,activar_punzon=>activar_punzon,
          led_enable=>led_enable_ext,led_ocupado_i=>led_ocupado,
          respuesta_valida=>respuesta_lista,codigo_respuesta=>codigo_recibido);
 respuesta_usb <= '1' when respuesta_lista='1' and origen_respuesta='0' else
                  evento_valido when evento_origen='0' else '0';
 respuesta_bt <= '1' when respuesta_lista='1' and origen_respuesta='1' else
                 evento_valido when evento_origen='1' else '0';
 codigo_usb <= codigo_recibido when respuesta_lista='1' else evento_codigo;
 codigo_bt <= codigo_recibido when respuesta_lista='1' else evento_codigo;
 C8_USB_TX : entity work.C8_TRANSMISION_UART
 generic map(CLOCK_HZ=>CLOCK_HZ,BAUD=>BAUD)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio,respuesta_valida=>respuesta_usb,
          codigo_respuesta=>codigo_usb,tx=>uart_tx,respuesta_ocupada=>tx_usb_ocupada);
 C8_BT_TX : entity work.C8_TRANSMISION_UART
 generic map(CLOCK_HZ=>CLOCK_HZ,BAUD=>BAUD_BT)
 port map(reloj=>clock_50mhz,reinicio_i=>reinicio,respuesta_valida=>respuesta_bt,
          codigo_respuesta=>codigo_bt,tx=>bt_tx,respuesta_ocupada=>tx_bt_ocupada);
end Estructural;
