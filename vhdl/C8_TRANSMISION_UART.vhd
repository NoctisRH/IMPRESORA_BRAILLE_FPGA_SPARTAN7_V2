library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

entity C8_UART_SERIAL is
  generic (CLOCK_HZ : positive := 50000000; BAUD : positive := 115200);
  port(reloj : in std_logic; reinicio_i : in std_logic; dato_entrada : in std_logic_vector(7 downto 0);
       enviar : in std_logic; ocupado : out std_logic; tx : out std_logic);
end C8_UART_SERIAL;
architecture RTL of C8_UART_SERIAL is
  constant CICLOS : positive := (CLOCK_HZ + BAUD/2) / BAUD;
  type tipo_estado is (REPOSO, INICIO_TX, BITS_DATOS, PARADA_TX);
  signal estado : tipo_estado := REPOSO;
  signal temporizador : integer range 0 to CICLOS-1 := 0;
  signal indice_bit : integer range 0 to 7 := 0;
  signal reg_desplazamiento : std_logic_vector(7 downto 0) := (others => '0');
  signal reg_tx : std_logic := '1';
begin
  tx <= reg_tx;
  ocupado <= '0' when estado = REPOSO else '1';
  process(reloj)
  begin
    if rising_edge(reloj) then
      if reinicio_i = '1' then
        estado <= REPOSO; temporizador <= 0; reg_tx <= '1'; indice_bit <= 0;
      else
        case estado is
          when REPOSO =>
            reg_tx <= '1'; temporizador <= 0;
            if enviar = '1' then reg_desplazamiento <= dato_entrada; estado <= INICIO_TX; end if;
          when INICIO_TX =>
            reg_tx <= '0';
            if temporizador = CICLOS-1 then temporizador <= 0; estado <= BITS_DATOS;
            else temporizador <= temporizador + 1; end if;
          when BITS_DATOS =>
            reg_tx <= reg_desplazamiento(indice_bit);
            if temporizador = CICLOS-1 then
              temporizador <= 0;
              if indice_bit = 7 then indice_bit <= 0; estado <= PARADA_TX;
              else indice_bit <= indice_bit + 1; end if;
            else temporizador <= temporizador + 1; end if;
          when PARADA_TX =>
            reg_tx <= '1';
            if temporizador = CICLOS-1 then temporizador <= 0; estado <= REPOSO;
            else temporizador <= temporizador + 1; end if;
        end case;
      end if;
    end if;
  end process;
end RTL;

library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

-- C8_TRANSMISION_UART: envio UART 8N1 y protocolo de respuesta.
-- Respuestas [0x5A][STATUS]. Protocolo stop-and-wait: solo una solicitud pendiente.
entity C8_TRANSMISION_UART is
  generic(CLOCK_HZ : positive := 50000000; BAUD : positive := 115200);
  port(reloj : in std_logic; reinicio_i : in std_logic;
       respuesta_valida : in std_logic; codigo_respuesta : in std_logic_vector(7 downto 0);
       tx : out std_logic; respuesta_ocupada : out std_logic);
end C8_TRANSMISION_UART;
architecture RTL of C8_TRANSMISION_UART is
  type tipo_estado is (ESPERAR_RESPUESTA, ENVIAR_CABECERA, ESPERAR_CABECERA_OCUPADA, ESPERAR_CABECERA_FIN,
                   ENVIAR_CODIGO, ESPERAR_CODIGO_OCUPADO, ESPERAR_CODIGO_FIN);
  signal estado : tipo_estado := ESPERAR_RESPUESTA;
  signal dato_tx : std_logic_vector(7 downto 0) := (others => '0');
  signal codigo_guardado : std_logic_vector(7 downto 0) := (others => '0');
  signal enviar_tx, tx_ocupado : std_logic := '0';
begin
  respuesta_ocupada <= '0' when estado = ESPERAR_RESPUESTA else '1';
  C8_SERIAL_TX: entity work.C8_UART_SERIAL
    generic map(CLOCK_HZ=>CLOCK_HZ, BAUD=>BAUD)
    port map(reloj=>reloj,reinicio_i=>reinicio_i,dato_entrada=>dato_tx,enviar=>enviar_tx,ocupado=>tx_ocupado,tx=>tx);
  process(reloj)
  begin
    if rising_edge(reloj) then
      enviar_tx <= '0';
      if reinicio_i = '1' then estado <= ESPERAR_RESPUESTA;
      else
        case estado is
          when ESPERAR_RESPUESTA =>
            if respuesta_valida = '1' then
              codigo_guardado <= codigo_respuesta;
              estado <= ENVIAR_CABECERA;
            end if;
          when ENVIAR_CABECERA =>
            if tx_ocupado = '0' then
              dato_tx <= x"5A"; enviar_tx <= '1'; estado <= ESPERAR_CABECERA_OCUPADA;
            end if;
          when ESPERAR_CABECERA_OCUPADA =>
            if tx_ocupado = '1' then estado <= ESPERAR_CABECERA_FIN; end if;
          when ESPERAR_CABECERA_FIN =>
            if tx_ocupado = '0' then estado <= ENVIAR_CODIGO; end if;
          when ENVIAR_CODIGO =>
            if tx_ocupado = '0' then
              dato_tx <= codigo_guardado; enviar_tx <= '1'; estado <= ESPERAR_CODIGO_OCUPADO;
            end if;
          when ESPERAR_CODIGO_OCUPADO =>
            if tx_ocupado = '1' then estado <= ESPERAR_CODIGO_FIN; end if;
          when ESPERAR_CODIGO_FIN =>
            if tx_ocupado = '0' then estado <= ESPERAR_RESPUESTA; end if;
        end case;
      end if;
    end if;
  end process;
end RTL;
