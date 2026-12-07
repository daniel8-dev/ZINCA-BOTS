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


def checar_admin(interaction: discord.Interaction) -> bool:
    admin_role = interaction.guild.get_role(config.ADMIN_ROLE_ID)
    return admin_role in interaction.user.roles


class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    admin_group = app_commands.Group(name="admin", description="Comandos administrativos do ZINCA")

    @admin_group.command(name="addproduto", description="Adicionar produto ao catálogo")
    @app_commands.describe(id="ID único", nome="Nome do produto", preco="Preço em reais", descricao="Descrição curta", estoque="Quantidade (-1 = ilimitado)", emoji="Emoji do produto")
    async def addproduto(self, interaction: discord.Interaction, id: str, nome: str, preco: float, descricao: str, estoque: int = -1, emoji: str = "🛒"):
        if not checar_admin(interaction):
            await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)
            return
        produtos = carregar_produtos()
        if any(p["id"] == id for p in produtos):
            await interaction.response.send_message(f"❌ ID `{id}` já existe.", ephemeral=True)
            return
        produtos.append({"id": id, "nome": nome, "preco": preco, "descricao": descricao, "estoque": estoque, "emoji": emoji})
        salvar_produtos(produtos)
        embed = discord.Embed(title="✅ Produto Adicionado", color=0x2ECC71)
        embed.add_field(name="Nome", value=f"{emoji} {nome}", inline=True)
        embed.add_field(name="Preço", value=f"R$ {preco:.2f}", inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @admin_group.command(name="removerproduto", description="Remover produto do catálogo")
    @app_commands.describe(produto_id="ID do produto a remover")
    async def removerproduto(self, interaction: discord.Interaction, produto_id: str):
        if not checar_admin(interaction):
            await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)
            return
        produtos = carregar_produtos()
        novo = [p for p in produtos if p["id"] != produto_id]
        if len(novo) == len(produtos):
            await interaction.response.send_message(f"❌ Produto `{produto_id}` não encontrado.", ephemeral=True)
            return
        salvar_produtos(novo)
        await interaction.response.send_message(f"✅ Produto `{produto_id}` removido.", ephemeral=True)

    @admin_group.command(name="estoque", description="Alterar estoque de um produto")
    @app_commands.describe(produto_id="ID do produto", quantidade="Nova quantidade (-1 = ilimitado)")
    async def estoque(self, interaction: discord.Interaction, produto_id: str, quantidade: int):
        if not checar_admin(interaction):
            await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)
            return
        produtos = carregar_produtos()
        for p in produtos:
            if p["id"] == produto_id:
                p["estoque"] = quantidade
                salvar_produtos(produtos)
                label = "Ilimitado" if quantidade == -1 else str(quantidade)
                await interaction.response.send_message(f"✅ Estoque de **{p['nome']}** atualizado para **{label}**.", ephemeral=True)
                return
        await interaction.response.send_message(f"❌ Produto `{produto_id}` não encontrado.", ephemeral=True)

    @admin_group.command(name="produtos", description="Listar todos os produtos")
    async def produtos(self, interaction: discord.Interaction):
        if not checar_admin(interaction):
            await interaction.response.send_message("❌ Sem permissão.", ephemeral=True)
            return
        produtos = carregar_produtos()
        embed = discord.Embed(title="📦 Produtos Cadastrados", color=config.EMBED_COLOR)
        for p in produtos:
            estoque_label = "Ilimitado" if p["estoque"] == -1 else ("❌ Sem estoque" if p["estoque"] == 0 else str(p["estoque"]))
            embed.add_field(name=f"{p['emoji']} {p['nome']} (`{p['id']}`)", value=f"R$ {p['preco']:.2f} | Estoque: {estoque_label}", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Admin(bot))
