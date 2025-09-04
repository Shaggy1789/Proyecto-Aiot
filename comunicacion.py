from twilio.rest import Client


ACCOUNT_SID = "USf884e43bda07c05b4228e21208b41688"  
AUTH_TOKEN = "TU_AUTH_TOKEN"    


client = Client(ACCOUNT_SID, AUTH_TOKEN)


twilio_whatsapp_number = "whatsapp:+14155238886"
# Número de destino (en formato internacional)
numero_destino = "whatsapp:+525571088095"  # Cambia por tu número

# Mensaje a enviar
mensaje = "🚀 Hola! Este es un mensaje de prueba desde Twilio y Python."

# Enviar el mensaje
message = client.messages.create(
    from_=twilio_whatsapp_number,
    body=mensaje,
    to=numero_destino
)

# Confirmar envío
print(f"Mensaje enviado con SID: {message.sid}")
