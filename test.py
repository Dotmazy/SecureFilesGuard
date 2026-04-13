import asyncio
import json
import uuid
from aiohttp import ClientSession, WSMsgType
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCIceCandidate

SERVER = "ws://93.22.8.13:8080/ws"

async def main():
    client_id = str(uuid.uuid4())
    pc = RTCPeerConnection()
    data_channel = None
    target_id = None
    is_initiator = False
    ws = None

    # ====================== ICE CANDIDATES ======================
    @pc.on("icecandidate")
    async def on_icecandidate(event):
        if event.candidate and target_id and ws:
            await ws.send_json({
                "type": "candidate",
                "candidate": event.candidate.candidate,
                "sdpMid": event.candidate.sdpMid,
                "sdpMLineIndex": event.candidate.sdpMLineIndex,
                "target": target_id
            })

    # ====================== DATA CHANNEL ======================
    @pc.on("datachannel")
    def on_datachannel(dc):
        nonlocal data_channel
        data_channel = dc
        print("📡 DataChannel reçu du pair")

        @dc.on("open")
        def on_open():
            print("✅ Canal ouvert !")
            asyncio.create_task(send_loop(dc))

        @dc.on("message")
        def on_message(msg):
            print(f"Reçu : {msg}")

    # ====================== BOUCLE D'ENVOI ======================
    async def send_loop(dc):
        while True:
            try:
                msg = await asyncio.get_event_loop().run_in_executor(None, input, "Message: ")
                if msg.strip():
                    dc.send(msg.strip())
            except Exception as e:
                print("Erreur envoi:", e)
                break

    # ====================== CONNEXION WEBSOCKET ======================
    async with ClientSession() as session:
        ws = await session.ws_connect(SERVER)
        await ws.send_json({"type": "register", "id": client_id})
        print(f"✅ Connecté avec l'ID : {client_id}")

        target_id = input("ID du client cible : ").strip()
        is_initiator = client_id < target_id

        # ====================== CRÉATION DU DATA CHANNEL ======================
        data_channel = pc.createDataChannel("chat")
        print("🔥 DataChannel créé, en attente de connexion...")

        @data_channel.on("open")
        def on_open():
            print("✅ Canal ouvert !")
            asyncio.create_task(send_loop(data_channel))

        @data_channel.on("message")
        def on_message(msg):
            print(f"Reçu : {msg}")

        # ====================== NÉGOCIATION DE L'OFFRE ======================
        if is_initiator:
            print("🔹 Je suis l'initiateur, j'envoie une offre...")
            offer = await pc.createOffer()
            await pc.setLocalDescription(offer)
            await ws.send_json({
                "type": "offer",
                "sdp": pc.localDescription.sdp,
                "sdpType": pc.localDescription.type,
                "target": target_id
            })

        # ====================== ÉCOUTE DES MESSAGES WEBSOCKET ======================
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue

                data = json.loads(msg.data)

                if data["type"] == "offer":
                    print("📨 Offre reçue")
                    await pc.setRemoteDescription(
                        RTCSessionDescription(sdp=data["sdp"], type=data["sdpType"])
                    )
                    answer = await pc.createAnswer()
                    await pc.setLocalDescription(answer)
                    await ws.send_json({
                        "type": "answer",
                        "sdp": pc.localDescription.sdp,
                        "sdpType": pc.localDescription.type,
                        "target": target_id
                    })

                elif data["type"] == "answer":
                    print("📨 Réponse reçue")
                    await pc.setRemoteDescription(
                        RTCSessionDescription(sdp=data["sdp"], type=data["sdpType"])
                    )

                elif data["type"] == "candidate":
                    candidate = RTCIceCandidate(
                        candidate=data["candidate"],
                        sdpMid=data.get("sdpMid"),
                        sdpMLineIndex=data.get("sdpMLineIndex")
                    )
                    pc.addIceCandidate(candidate)

        except Exception as e:
            print(f"⚠️ Déconnecté du serveur de signalisation : {e}")
            print("🔄 La connexion directe entre pairs reste active.")

        # ====================== ATTENTE INDÉFINIE POUR GARDER LE DATA CHANNEL ACTIF ======================
        while True:
            await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(main())
