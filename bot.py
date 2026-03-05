#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎮 GamerPower Discord Bot
Monitorea y notifica nuevos giveaways automáticamente
"""

import discord
from discord.ext import commands, tasks
from discord import app_commands
import requests
import json
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
import asyncio
import os
import discord
from discord.ext import commands
from aiohttp import web # Importar web server

# Configurar el servidor web
async def handle_request(request):
    return web.Response(text="Bot funcionando 24/7")

app = web.Application()
app.add_routes([web.get('/', handle_request)])

# Función para correr el servidor web junto al bot
async def run_web_server():
    runner = web.AppRunner(app)
    await runner.setup()
    # Render usa el puerto de la variable de entorno PORT
    site = web.TCPSite(runner, '0.0.0.0', int(os.environ.get('PORT', 3000)))
    await site.start()

# Tu clase de bot o cliente
bot = commands.Bot(command_prefix='!', intents=discord.Intents.all())

@bot.event
async def on_ready():
    print(f'Logueado como {bot.user}')

# Iniciar todo
import asyncio

async def main():
    await run_web_server() # Iniciar servidor web
    await bot.start('TU_TOKEN_AQUI') # Iniciar bot

# Ejecutar
# NOTA: Asegúrate de pasar el token por variables de entorno en producción
# Para este ejemplo lo pongo directo, pero usa os.environ.get('TOKEN')
asyncio.run(main())

# ==================== CARGAR VARIABLES DE ENTORNO ====================
load_dotenv()

# ==================== CONFIGURACIÓN ====================
class Config:
    BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN")
    API_URL = "https://www.gamerpower.com/api/giveaways"
    DATA_FILE = "giveaways_data.json"
    CHECK_INTERVAL = 300  # 5 minutos
    
    # Filtros
    PLATFORM_FILTER = []  # ['steam', 'epic-games-store']
    MIN_WORTH = 0
    TYPE_FILTER = []  # ['Game', 'DLC']
    
    # Canales para notificaciones
    NOTIFICATION_CHANNEL_ID = None  # ID del canal (opcional)

# ==================== CLASE PRINCIPAL DEL BOT ====================
class GamerPowerBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        
        super().__init__(
            command_prefix='!',
            intents=intents,
            description='🎮 Bot que monitorea giveaways de GamerPower'
        )
        
        self.old_giveaways = []
        self.last_check = None
        
    async def on_ready(self):
        """Cuando el bot está listo"""
        print(f'✅ {self.user.name} está en línea!')
        print(f'📊 En {len(self.guilds)} servidor(es)')
        
        # Cargar datos previos
        self.load_data()
        
        # Iniciar tarea de monitoreo
        self.monitor_giveaways.start()
        
        # Sincronizar comandos slash
        await self.tree.sync()
        
    async def on_command_error(self, ctx, error):
        """Manejo de errores de comandos"""
        if isinstance(error, commands.CommandNotFound):
            await ctx.send("❌ Comando no encontrado. Usa `!help` para ver la lista.")
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ No tienes permisos para usar este comando.")
        else:
            await ctx.send(f"❌ Error: {str(error)}")
            print(f"Error: {error}")
    
    # ==================== CARGAR/GUARDAR DATOS ====================
    def load_data(self):
        """Carga giveaways previos"""
        if os.path.exists(Config.DATA_FILE):
            try:
                with open(Config.DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.old_giveaways = data.get('giveaways', [])
                    self.last_check = data.get('last_check')
                    print(f"📁 Datos cargados: {len(self.old_giveaways)} giveaways")
            except Exception as e:
                print(f"❌ Error cargando datos: {e}")
                self.old_giveaways = []
        else:
            print("📁 No hay datos previos, se creará nuevo archivo")
    
    def save_data(self, giveaways):
        """Guarda giveaways localmente"""
        try:
            with open(Config.DATA_FILE, 'w', encoding='utf-8') as f:
                json.dump({
                    'giveaways': giveaways,
                    'last_check': datetime.now().isoformat()
                }, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"❌ Error guardando datos: {e}")
    
    # ==================== FUNCIONES DE LA API ====================
    def fetch_giveaways(self):
        """Obtiene giveaways de la API"""
        try:
            params = {'sort-by': 'date'}
            response = requests.get(Config.API_URL, params=params, timeout=30)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"❌ Error fetching API: {e}")
            return None
    
    def filter_giveaways(self, giveaways):
        """Aplica filtros"""
        filtered = []
        for gw in giveaways:
            # Filtro por valor
            if gw.get('worth', '$0') != 'N/A':
                try:
                    worth = float(gw['worth'].replace('$', '').replace(',', ''))
                    if worth < Config.MIN_WORTH:
                        continue
                except:
                    pass
            
            # Filtro por plataforma
            if Config.PLATFORM_FILTER:
                platforms = gw.get('platforms', '').lower()
                if not any(p.lower() in platforms for p in Config.PLATFORM_FILTER):
                    continue
            
            # Filtro por tipo
            if Config.TYPE_FILTER and gw.get('type') not in Config.TYPE_FILTER:
                continue
            
            filtered.append(gw)
        
        return filtered
    
    def detect_new_giveaways(self, current):
        """Detecta nuevos giveaways"""
        old_ids = {gw['id'] for gw in self.old_giveaways}
        return [gw for gw in current if gw['id'] not in old_ids]
    
    # ==================== CREAR EMBED ====================
    def create_giveaway_embed(self, giveaway):
        """Crea un embed atractivo para Discord"""
        embed = discord.Embed(
            title=f"🎁 {giveaway.get('title', 'Nuevo Giveaway')}",
            description=giveaway.get('description', '')[:1000],
            color=discord.Color.green(),
            url=giveaway.get('open_giveaway', '')
        )
        
        # Thumbnail
        if giveaway.get('thumbnail'):
            embed.set_thumbnail(url=giveaway['thumbnail'])
        
        # Fields
        embed.add_field(name="💰 Valor", value=giveaway.get('worth', 'N/A'), inline=True)
        embed.add_field(name="🖥️ Plataforma", value=giveaway.get('platforms', 'N/A'), inline=True)
        embed.add_field(name="📅 Publicado", value=giveaway.get('published_date', 'N/A')[:10], inline=True)
        
        if giveaway.get('end_date') and giveaway['end_date'] != 'N/A':
            embed.add_field(name="⏰ Expira", value=giveaway['end_date'][:10], inline=True)
        
        embed.add_field(name="👥 Usuarios", value=str(giveaway.get('users', 0)), inline=True)
        embed.add_field(name="📦 Tipo", value=giveaway.get('type', 'N/A'), inline=True)
        
        # Botón de reclamar
        embed.set_footer(text="🎮 GamerPower Bot • Haz clic en el título para reclamar")
        embed.timestamp = datetime.utcnow()
        
        return embed
    
    # ==================== TAREA DE MONITOREO ====================
    @tasks.loop(seconds=Config.CHECK_INTERVAL)
    async def monitor_giveaways(self):
        """Monitorea nuevos giveaways automáticamente"""
        print(f"🔍 Verificando giveaways... ({datetime.now().strftime('%H:%M:%S')})")
        
        giveaways = self.fetch_giveaways()
        if not giveaways:
            return
        
        filtered = self.filter_giveaways(giveaways)
        new_giveaways = self.detect_new_giveaways(filtered)
        
        if new_giveaways:
            print(f"✨ {len(new_giveaways)} nuevos giveaways detectados!")
            
            # Enviar a todos los servidores o canal específico
            for giveaway in new_giveaways:
                embed = self.create_giveaway_embed(giveaway)
                
                if Config.NOTIFICATION_CHANNEL_ID:
                    # Canal específico
                    channel = self.get_channel(Config.NOTIFICATION_CHANNEL_ID)
                    if channel:
                        await channel.send(embed=embed)
                else:
                    # Todos los servidores
                    for guild in self.guilds:
                        for channel in guild.text_channels:
                            if 'giveaway' in channel.name.lower() or 'anuncio' in channel.name.lower() or 'bot' in channel.name.lower():
                                try:
                                    await channel.send(embed=embed)
                                    break  # Solo un canal por servidor
                                except:
                                    continue
            
            # Actualizar datos
            self.old_giveaways = filtered
            self.save_data(filtered)
        else:
            print("✅ No hay nuevos giveaways")
    
    @monitor_giveaways.before_loop
    async def before_monitor(self):
        """Esperar a que el bot esté listo"""
        await self.wait_until_ready()
    
    # ==================== COMANDOS SLASH (/) ====================
    @app_commands.command(name="giveaways", description="🎁 Ver lista de giveaways activos")
    async def giveaways_cmd(self, interaction: discord.Interaction):
        """Muestra los giveaways actuales"""
        await interaction.response.defer()
        
        giveaways = self.fetch_giveaways()
        if not giveaways:
            await interaction.followup.send("❌ No se pudieron obtener los giveaways.")
            return
        
        filtered = self.filter_giveaways(giveaways[:10])  # Top 10
        
        embed = discord.Embed(
            title="🎮 Top 10 Giveaways Activos",
            description=f"Total: {len(giveaways)} giveaways | Valor total: ${sum(float(g.get('worth', '0').replace('$','').replace(',','')) for g in giveaways if g.get('worth') != 'N/A'):.2f}",
            color=discord.Color.blue()
        )
        
        for i, gw in enumerate(filtered, 1):
            embed.add_field(
                name=f"{i}. {gw.get('title', 'Sin título')}",
                value=f"💰 {gw.get('worth', 'N/A')} | 🖥️ {gw.get('platforms', 'N/A')}\n[Reclamar]({gw.get('open_giveaway', '')})",
                inline=False
            )
        
        embed.set_footer(text="🎮 GamerPower Bot")
        embed.timestamp = datetime.utcnow()
        
        await interaction.followup.send(embed=embed)
    
    @app_commands.command(name="filter", description="🔧 Configurar filtros del bot")
    @app_commands.describe(
        platform="Plataforma a filtrar (steam, epic, etc.)",
        min_worth="Valor mínimo en USD",
        type="Tipo de giveaway (Game, DLC, Beta)"
    )
    async def filter_cmd(self, interaction: discord.Interaction, 
                         platform: str = None, 
                         min_worth: float = None,
                         type: str = None):
        """Configura filtros para las notificaciones"""
        if platform:
            Config.PLATFORM_FILTER = [platform]
        if min_worth:
            Config.MIN_WORTH = min_worth
        if type:
            Config.TYPE_FILTER = [type]
        
        embed = discord.Embed(
            title="✅ Filtros Actualizados",
            description=f"🖥️ Plataforma: {Config.PLATFORM_FILTER or 'Todos'}\n💰 Valor mínimo: ${Config.MIN_WORTH}\n📦 Tipo: {Config.TYPE_FILTER or 'Todos'}",
            color=discord.Color.green()
        )
        
        await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="status", description="📊 Ver estado del bot")
    async def status_cmd(self, interaction: discord.Interaction):
        """Muestra el estado del bot"""
        embed = discord.Embed(
            title="🤖 Estado del Bot",
            color=discord.Color.blue()
        )
        
        embed.add_field(name="📊 Giveaways monitoreados", value=len(self.old_giveaways), inline=True)
        embed.add_field(name="🕐 Última verificación", value=self.last_check or "Nunca", inline=True)
        embed.add_field(name="🔄 Próxima verificación", value=f"en {Config.CHECK_INTERVAL} segundos", inline=True)
        embed.add_field(name="🌐 Servidores", value=len(self.guilds), inline=True)
        embed.add_field(name="👤 Usuario", value=self.user.name, inline=True)
        embed.add_field(name="⏱️ Intervalo", value=f"{Config.CHECK_INTERVAL}s", inline=True)
        
        await interaction.response.send_message(embed=embed)
    
    @app_commands.command(name="help", description="❓ Mostrar ayuda")
    async def help_cmd(self, interaction: discord.Interaction):
        """Muestra ayuda del bot"""
        embed = discord.Embed(
            title="🎮 GamerPower Bot - Ayuda",
            description="Comandos disponibles:",
            color=discord.Color.blue()
        )
        
        embed.add_field(name="/giveaways", value="Ver lista de giveaways activos", inline=False)
        embed.add_field(name="/filter", value="Configurar filtros de notificación", inline=False)
        embed.add_field(name="/status", value="Ver estado del bot", inline=False)
        embed.add_field(name="/help", value="Mostrar este mensaje", inline=False)
        
        embed.add_field(name="!check", value="Forzar verificación manual", inline=False)
        embed.add_field(name="!stats", value="Ver estadísticas", inline=False)
        
        embed.set_footer(text="🎮 GamerPower Bot v1.0")
        
        await interaction.response.send_message(embed=embed)
    
    # ==================== COMANDOS DE TEXTO (LEGACY) ====================
    @commands.command(name="check")
    async def check_cmd(self, ctx):
        """Forzar verificación manual"""
        msg = await ctx.send("🔍 Verificando giveaways...")
        
        giveaways = self.fetch_giveaways()
        if giveaways:
            new = self.detect_new_giveaways(self.filter_giveaways(giveaways))
            await msg.edit(content=f"✅ Verificación completa. {len(new)} nuevos giveaways detectados.")
        else:
            await msg.edit(content="❌ Error al verificar.")
    
    @commands.command(name="stats")
    async def stats_cmd(self, ctx):
        """Ver estadísticas"""
        embed = discord.Embed(title="📊 Estadísticas", color=discord.Color.blue())
        embed.add_field(name="Giveaways guardados", value=len(self.old_giveaways))
        embed.add_field(name="Servidores", value=len(self.guilds))
        embed.add_field(name="Última verificación", value=self.last_check or "Nunca")
        await ctx.send(embed=embed)

# ==================== EJECUCIÓN ====================
if __name__ == "__main__":
    if not Config.BOT_TOKEN:
        print("❌ Error: No se encontró DISCORD_BOT_TOKEN en las variables de entorno")
        print("📝 Crea un archivo .env con: DISCORD_BOT_TOKEN=tu_token_aqui")
        exit(1)
    
    bot = GamerPowerBot()
    bot.run(Config.BOT_TOKEN)
