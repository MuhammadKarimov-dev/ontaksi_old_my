import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

class SessionConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user_id = self.scope['user'].id
        self.room_group_name = f'user_{self.user_id}'
        
        # Guruhga qo'shilish
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()

    async def disconnect(self, close_code):
        # Guruhdan chiqish
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    async def receive(self, text_data):
        text_data_json = json.loads(text_data)
        message = text_data_json['message']
        
        # Guruhga xabar yuborish
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'session_message',
                'message': message
            }
        )

    async def session_message(self, event):
        message = event['message']
        
        # WebSocket orqali xabar yuborish
        await self.send(text_data=json.dumps({
            'message': message
        })) 