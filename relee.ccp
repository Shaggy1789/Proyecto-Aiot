/*
  Código para ESP32 - Control de Relé vía Bluetooth (RFCOMM)
  Compatible con tu API Flask que envía '1' y '0'
  
  Conexiones:
  - Pin del relé -> GPIO 26 (puedes cambiarlo)
  - Bluetooth: integrado del ESP32
*/

#include <BluetoothSerial.h>

// Configuración de pines
const int RELE_PIN = 26;     // Pin donde conectas el módulo relé
const int LED_PIN = 2;       // LED integrado del ESP32 (opcional, para feedback)

// Variables
BluetoothSerial SerialBT;
String comando_recibido = "";
bool rele_estado = false;    // false = apagado, true = encendido

void setup() {
  // Inicializar puerto serie para debug
  Serial.begin(115200);
  
  // Configurar pines
  pinMode(RELE_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  
  // Estado inicial: relé apagado
  digitalWrite(RELE_PIN, LOW);
  digitalWrite(LED_PIN, LOW);
  
  // Iniciar Bluetooth con nombre identificable
  SerialBT.begin("ESP32_Rele_Control");  // Cambia este nombre si quieres
  Serial.println("ESP32 listo para conectar por Bluetooth");
  Serial.print("MAC Address: ");
  Serial.println(SerialBT.getMacString());
  
  Serial.println("Comandos disponibles:");
  Serial.println("  '1' - Encender relé");
  Serial.println("  '0' - Apagar relé");
}

void loop() {
  // Verificar si hay datos recibidos por Bluetooth
  if (SerialBT.available()) {
    comando_recibido = SerialBT.readString();
    comando_recibido.trim();  // Eliminar saltos de línea y espacios
    
    Serial.print("Comando recibido: ");
    Serial.println(comando_recibido);
    
    // Procesar comando
    if (comando_recibido == "1") {
      // Encender relé
      digitalWrite(RELE_PIN, HIGH);
      digitalWrite(LED_PIN, HIGH);
      rele_estado = true;
      
      // Enviar confirmación de vuelta a tu API
      SerialBT.println("OK: Rele encendido");
      Serial.println(">>> Rele ENCENDIDO");
      
    } 
    else if (comando_recibido == "0") {
      // Apagar relé
      digitalWrite(RELE_PIN, LOW);
      digitalWrite(LED_PIN, LOW);
      rele_estado = false;
      
      // Enviar confirmación
      SerialBT.println("OK: Rele apagado");
      Serial.println(">>> Rele APAGADO");
      
    }
    else {
      // Comando no reconocido
      SerialBT.println("ERROR: Comando invalido");
      Serial.print(">>> Comando no reconocido: ");
      Serial.println(comando_recibido);
    }
    
    comando_recibido = "";  // Limpiar buffer
  }
  
  // Pequeña pausa para evitar saturar el loop
  delay(10);
}