import discord
from discord import app_commands
from discord.ext import commands
import json
import config


def carregar_produtos():
    with open("data/produtos.json", "r", encoding="utf-8") as f:
        return json.load(f)


def salvar_produtos(produtos):
    with open("data/produtos.json", "w", encoding="utf-8") as f:
        json.dump(produtos, f, ensure_ascii=False, indent=2)


class BotaoProduto(discord.ui.Button):
    def __init__(self, produto: dict):
        super().__init__(
            label=f"{produto['emoji']} {produto['nome']} — R$ {produto['preco']:.2f}",
            style=discord.ButtonStyle.secondary,
            custom_id=f"comprar_{produto['id']}"
        )
        self.produto = produto

    async def callback(self, interaction: discord.Interaction):
        if self.produto["estoque"] == 0:
            await interaction.response.send_message("❌ Produto fora de estoque.", ephemeral=True)
            return
        await abrir_ticket(interaction, self.produto)


class ViewLoja(discord.ui.View):
    def __init__(self, produtos: list):
        super().__init__(timeout=None)
        for p in produtos:
            self.add_item(BotaoProduto(p))


async def abrir_ticket(interaction: discord.Interaction, produto: dict):
    guild = interaction.guild
    membro = interaction.user
    nome_canal = f"ticket-{membro.name.lower().replace(' ', '-')}"
    existente = discord.utils.get(guild.text_channels, name=nome_canal)
    if existente:
        await interaction.response.send_message(f"❌ Você já tem um ticket aberto: {existente.mention}", ephemeral=True)
        return
    categoria = guild.get_channel(config.TICKET_CATEGORY_ID)
    admin_role = guild.get_role(config.ADMIN_ROLE_ID)
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        membro: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
    }
    if admin_role:
        overwrites[admin_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True)
    canal = await guild.create_text_channel(name=nome_canal, category=categoria, overwrites=overwrites, topic=f"Pedido de {membro} | Produto: {produto['nome']}")
    embed = discord.Embed(title="🛒 Novo Pedido — ZINCA", description=config.TICKET_WELCOME.format(mention=membro.mention, produto=produto["nome"], preco=f"{produto['preco']:.2f}", descricao=produto["descricao"]), color=config.EMBED_COLOR)
    embed.set_footer(text="ZINCA • Sistema de Vendas")
    view_ticket = ViewTicket(produto=produto, comprador=membro)
    await canal.send(content=membro.mention, embed=embed, view=view_ticket)
    if config.PAYMENT_METHOD == "pix":
        pix_embed = discord.Embed(title="💸 Pagamento via PIX", color=0x2ECC71)
        pix_embed.add_field(name="Chave PIX", value=f"`{config.PIX_KEY}`", inline=False)
        pix_embed.add_field(name="Valor", value=f"R$ {produto['preco']:.2f}", inline=True)
        pix_embed.set_footer(text="Após pagar, aguarde o admin confirmar.")
        await canal.send(embed=pix_embed)
    await interaction.response.send_message(f"✅ Ticket criado: {canal.mention}", ephemeral=True)


class ViewTicket(discord.ui.View):
    def __init__(self, produto: dict, comprador: discord.Member):
        super().__init__(timeout=None)
        self.produto = produto
        self.comprador = comprador

    @discord.ui.button(label="✅ Confirmar Pagamento", style=discord.ButtonStyle.success, custom_id="confirmar_pag")
    async def confirmar(self, interaction: discord.Interaction, button: discord.ui.Button):
        admin_role = interaction.guild.get_role(config.ADMIN_ROLE_ID)
        if admin_role not in interaction.user.roles:
            await interaction.response.send_message("❌ Apenas admins podem confirmar.", ephemeral=True)
            return
        await confirmar_pagamento(interaction, self.produto, self.comprador)

    @discord.ui.button(label="🗑️ Fechar Ticket", style=discord.ButtonStyle.danger, custom_id="fechar_ticket")
    async def fechar(self, interaction: discord.Interaction, button: discord.ui.Button):
        admin_role = interaction.guild.get_role(config.ADMIN_ROLE_ID)
        if admin_role not in interaction.user.roles and interaction.user != self.comprador:
            await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)
            return
        await interaction.response.send_message("🗑️ Fechando ticket em 5 segundos...")
        import asyncio
        await asyncio.sleep(5)
        await interaction.channel.delete()


async def confirmar_pagamento(interaction: discord.Interaction, produto: dict, comprador: discord.Member):
    guild = interaction.guild
    if config.BUYER_ROLE_ID:
        cargo = guild.get_role(config.BUYER_ROLE_ID)
        if cargo:
            try:
                await comprador.add_roles(cargo, reason=f"ZINCA: compra de {produto['nome']}")
            except discord.Forbidden:
                pass
    produtos = carregar_produtos()
    for p in produtos:
        if p["id"] == produto["id"] and p["estoque"] > 0:
            p["estoque"] -= 1
            break
    salvar_produtos(produtos)
    embed = discord.Embed(title="✅ Pagamento Confirmado — ZINCA", description=config.TICKET_CONFIRMED.format(mention=comprador.mention, produto=produto["nome"]), color=0x2ECC71)
    await interaction.channel.send(embed=embed)
    await interaction.response.send_message("✅ Confirmado.", ephemeral=True)
    log_channel = guild.get_channel(config.LOG_CHANNEL_ID)
    if log_channel:
        log_embed = discord.Embed(title="📋 Venda Registrada", color=config.EMBED_COLOR)
        log_embed.add_field(name="Comprador", value=comprador.mention, inline=True)
        log_embed.add_field(name="Produto", value=produto["nome"], inline=True)
        log_embed.add_field(name="Valor", value=f"R$ {produto['preco']:.2f}", inline=True)
        await log_channel.send(embed=log_embed)


class Loja(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="loja", description="Ver o catálogo de produtos do ZINCA")
    async def loja(self, interaction: discord.Interaction):
        produtos = carregar_produtos()
        disponiveis = [p for p in produtos if p["estoque"] != 0]
        embed = discord.Embed(title="🏪 Loja ZINCA", description="Escolha um produto abaixo para iniciar sua compra.", color=config.EMBED_COLOR)
        for p in produtos:
            status = f"R$ {p['preco']:.2f}"
            if p["estoque"] == 0:
                status += " ❌ Sem estoque"
            elif p["estoque"] > 0:
                status += f" • {p['estoque']} disponível(eis)"
            embed.add_field(name=f"{p['emoji']} {p['nome']}", value=f"{p['descricao']}\n**{status}**", inline=False)
        embed.set_footer(text="ZINCA • Clique no botão do produto para comprar")
        view = ViewLoja(disponiveis)
        await interaction.response.send_message(embed=embed, view=view)

    @app_commands.command(name="comprar", description="Iniciar compra de um produto pelo ID")
    @app_commands.describe(produto_id="ID do produto (ex: produto1)")
    async def comprar(self, interaction: discord.Interaction, produto_id: str):
        produtos = carregar_produtos()
        produto = next((p for p in produtos if p["id"] == produto_id), None)
        if not produto:
            await interaction.response.send_message(f"❌ Produto `{produto_id}` não encontrado.", ephemeral=True)
            return
        if produto["estoque"] == 0:
            await interaction.response.send_message("❌ Produto fora de estoque.", ephemeral=True)
            return
        await abrir_ticket(interaction, produto)


async def setup(bot):
    await bot.add_cog(Loja(bot))
