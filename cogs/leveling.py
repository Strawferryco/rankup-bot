import discord
from discord.ext import commands
import sqlite3
import random
import time

class Leveling(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.conn = sqlite3.connect("data/levels.db")
        self.c = self.conn.cursor()
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS levels (
                user_id INTEGER,
                guild_id INTEGER,
                xp INTEGER,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        self.conn.commit()
        self.cooldowns = {}
        # Level-role mapping per server
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS level_roles (
                guild_id INTEGER,
                level INTEGER,
                role_name TEXT,
                PRIMARY KEY (guild_id, level)
            )
        """)
        self.conn.commit()
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS streaks (
                user_id INTEGER,
                guild_id INTEGER,
                streak INTEGER,
                last_claim REAL,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        self.conn.commit()
        # Add this inside your Cog, right after __init__
        self.level_roles = {
            2: "Novice",
            5: "Veteran",
            10: "Elite"
        }
        # Premium servers
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS premium_guilds (
                guild_id INTEGER PRIMARY KEY
            )
        """)
        self.conn.commit()
        # Guild XP multipliers
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS guild_settings (
                guild_id INTEGER PRIMARY KEY,
                xp_multiplier REAL DEFAULT 1.0
            )
        """)
        self.conn.commit()
        # Temporary XP boosts
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS xp_boosts (
                guild_id INTEGER PRIMARY KEY,
                multiplier REAL,
                end_time REAL
            )
        """)
        self.conn.commit()
        # Daily rewards
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS daily_rewards (
                user_id INTEGER,
                guild_id INTEGER,
                last_claim REAL,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        self.conn.commit()
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS economy (
                user_id INTEGER,
                guild_id INTEGER,
                coins INTEGER,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        self.conn.commit()
        self.c.execute("""
            CREATE TABLE IF NOT EXISTS daily_challenges (
                user_id INTEGER,
                guild_id INTEGER,
                challenge_type TEXT,
                target INTEGER,
                progress INTEGER,
                last_reset REAL,
                completed INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, guild_id)
            )
        """)
        self.conn.commit()

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or message.guild is None:
            return

        key = (message.guild.id, message.author.id)
        now = time.time()

        # Cooldown: 60 seconds
        if key in self.cooldowns:
            if now - self.cooldowns[key] < 60:
                return

        self.cooldowns[key] = now

        challenge_type, target, progress, completed = self.get_or_create_challenge(message.author.id, message.guild.id)

        if not completed:
            if challenge_type == "messages":
                progress += 1

        # Base XP
        base_xp = random.randint(5, 15)

        # Permanent multiplier
        self.c.execute("SELECT xp_multiplier FROM guild_settings WHERE guild_id = ?", (message.guild.id,))
        row = self.c.fetchone()
        permanent_multiplier = row[0] if row else 1.0

        # Temporary boost
        self.c.execute("SELECT multiplier, end_time FROM xp_boosts WHERE guild_id = ?", (message.guild.id,))
        boost = self.c.fetchone()

        boost_multiplier = 1.0
        if boost:
            stored_multiplier, end_time = boost
            if time.time() < end_time:
                boost_multiplier = stored_multiplier
            else:
                self.c.execute("DELETE FROM xp_boosts WHERE guild_id = ?", (message.guild.id,))
                self.conn.commit()

        # Final XP gain (STACKED)
        xp_gain = int(base_xp * permanent_multiplier * boost_multiplier)

        # 🔥 FETCH CURRENT XP
        self.c.execute(
            "SELECT xp FROM levels WHERE user_id = ? AND guild_id = ?",
            (message.author.id, message.guild.id)
        )
        row = self.c.fetchone()

        prev_xp = row[0] if row else 0
        new_xp = prev_xp + xp_gain

        # 🔥 INSERT OR UPDATE XP
        self.c.execute("""
            INSERT INTO levels (user_id, guild_id, xp)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, guild_id)
            DO UPDATE SET xp = excluded.xp
        """, (message.author.id, message.guild.id, new_xp))

        self.conn.commit()

        if challenge_type == "earn_xp":
            progress += xp_gain

        self.c.execute("""
            UPDATE daily_challenges
            SET progress = ?
            WHERE user_id = ? AND guild_id = ?
        """, (progress, message.author.id, message.guild.id))
        self.conn.commit()

        if progress >= target and not completed:
            reward = random.randint(100, 250)

            self.c.execute("SELECT 1 FROM premium_guilds WHERE guild_id = ?", (guild_id,))
            is_premium = self.c.fetchone()

            if is_premium:
                reward = int(reward * 2)
                reward_text = f"💎 PREMIUM BONUS! +{reward} coins"
            else:
                reward_text = f"+{reward} coins"

            # Give coins
            self.c.execute(
                "SELECT coins FROM economy WHERE user_id = ? AND guild_id = ?",
                (user_id, guild_id)
            )
            row = self.c.fetchone()
            coins = row[0] if row else 0
            coins += reward

            self.c.execute("""
                INSERT INTO economy (user_id, guild_id, coins)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, guild_id)
                DO UPDATE SET coins = excluded.coins
            """, (user_id, guild_id, coins))

            self.c.execute("""
                UPDATE daily_challenges
                SET completed = 1
                WHERE user_id = ? AND guild_id = ?
            """, (user_id, guild_id))

            self.conn.commit()

            await message.channel.send(
                f"🎯 {message.author.mention} completed their daily challenge! +{reward} coins"
            )

        # Level calculation
        prev_level = prev_xp // 100
        new_level = new_xp // 100

        coins_gain = random.randint(1, 5)

        self.c.execute(
            "SELECT coins FROM economy WHERE user_id = ? AND guild_id = ?",
            (message.author.id, message.guild.id)
        )
        row = self.c.fetchone()
        current_coins = row[0] if row else 0
        new_coins = current_coins + coins_gain

        self.c.execute("""
            INSERT INTO economy (user_id, guild_id, coins)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, guild_id)
            DO UPDATE SET coins = excluded.coins
        """, (message.author.id, message.guild.id, new_coins))

        self.conn.commit()

        # Level-up check
        if new_level > prev_level:
            try:
                xp_for_next = (new_level + 1) * 100
                xp_remaining = xp_for_next - new_xp

                embed = discord.Embed(
                    title="🎉 LEVEL UP!",
                    description=(
                        f"{message.author.mention} reached **Level {new_level}**!\n\n"
                        f"**Total XP:** {new_xp}\n"
                        f"**Next Level In:** {xp_remaining} XP"
                    ),
                    color=discord.Color.gold()
                )

                embed.set_thumbnail(url=message.author.display_avatar.url)
                await message.channel.send(embed=embed)

                # Role reward
                self.c.execute(
                    "SELECT role_name FROM level_roles WHERE guild_id = ? AND level = ?",
                    (message.guild.id, new_level)
                )
                row = self.c.fetchone()
                if row:
                    role_name = row[0]
                    role = discord.utils.get(message.guild.roles, name=role_name)
                    if role:
                        await message.author.add_roles(role)
                        await message.channel.send(
                            f"✅ {message.author.mention} received the **{role_name}** role!"
                        )

            except Exception as e:
                print("Level-up error:", e)

    @commands.slash_command(name="rank", description="See your level and XP")
    async def rank(self, ctx):
        self.c.execute(
            "SELECT xp FROM levels WHERE user_id = ? AND guild_id = ?",
            (ctx.author.id, ctx.guild.id)
        )
        row = self.c.fetchone()
        xp = row[0] if row else 0
        level = xp // 100

        await ctx.respond(
            f"🏆 **{ctx.author.display_name}**\n"
            f"Level: **{level}**\n"
            f"XP: **{xp}**"
        )
    
    @commands.slash_command(name="balance", description="Check your coins")
    async def balance(self, ctx):
        self.c.execute(
            "SELECT coins FROM economy WHERE user_id = ? AND guild_id = ?",
            (ctx.author.id, ctx.guild.id)
        )
        row = self.c.fetchone()
        coins = row[0] if row else 0

        await ctx.respond(f"💰 You have **{coins} coins**")

    @commands.slash_command(name="challenge", description="View your daily challenge")
    async def challenge(self, ctx):
        challenge_type, target, progress, completed = self.get_or_create_challenge(ctx.author.id, ctx.guild.id)

        names = {
            "messages": "Send messages 💬",
            "earn_xp": "Earn XP ⚡",
            "gamble": "Gamble coins 🎰"
        }

        status = "✅ Completed" if completed else f"{progress}/{target}"

        await ctx.respond(
            f"🎯 **Daily Challenge**\n\n"
            f"**{names[challenge_type]}**\n"
            f"Progress: **{status}**"
        )

    @commands.slash_command(name="coinflip", description="Bet coins on a coinflip")
    async def coinflip(self, ctx, amount: int):
        user_id = ctx.author.id
        guild_id = ctx.guild.id

        # Get balance
        self.c.execute(
            "SELECT coins FROM economy WHERE user_id = ? AND guild_id = ?",
            (user_id, guild_id)
        )
        row = self.c.fetchone()
        coins = row[0] if row else 0

        if amount <= 0 or amount > coins:
            await ctx.respond("❌ Invalid bet amount.")
            return

        if random.choice(["win", "lose"]) == "win":
            coins += amount
            result = f"🎉 You WON! +{amount} coins"
        else:
            coins -= amount
            result = f"💀 You LOST! -{amount} coins"

        self.c.execute("""
            INSERT INTO economy (user_id, guild_id, coins)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, guild_id)
            DO UPDATE SET coins = excluded.coins
        """, (user_id, guild_id, coins))
        self.conn.commit()

        challenge_type, target, progress, completed = self.get_or_create_challenge(user_id, guild_id)

        if not completed and challenge_type == "gamble":
            progress += 1

            self.c.execute("""
                UPDATE daily_challenges
                SET progress = ?
                WHERE user_id = ? AND guild_id = ?
            """, (progress, user_id, guild_id))
            self.conn.commit()

        if progress >= target and not completed:
            reward = random.randint(100, 250)

            self.c.execute("SELECT 1 FROM premium_guilds WHERE guild_id = ?", (guild_id,))
            is_premium = self.c.fetchone()

            if is_premium:
                reward = int(reward * 2)
                reward_text = f"💎 PREMIUM BONUS! +{reward} coins"
            else:
                reward_text = f"+{reward} coins"

            # Give coins
            self.c.execute(
                "SELECT coins FROM economy WHERE user_id = ? AND guild_id = ?",
                (user_id, guild_id)
            )
            row = self.c.fetchone()
            coins = row[0] if row else 0
            coins += reward

            self.c.execute("""
                INSERT INTO economy (user_id, guild_id, coins)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, guild_id)
                DO UPDATE SET coins = excluded.coins
            """, (user_id, guild_id, coins))

            self.c.execute("""
                UPDATE daily_challenges
                SET completed = 1
                WHERE user_id = ? AND guild_id = ?
            """, (user_id, guild_id))

            self.conn.commit()

            await message.channel.send(
                f"🎯 {message.author.mention} completed their daily challenge! +{reward} coins"
            )

        await ctx.respond(result)

    @commands.slash_command(name="levelrole", description="Set a role to be given at a certain level")
    @commands.has_permissions(administrator=True)
    async def levelrole(self, ctx, level: int, role_name: str):
        """Server admins can assign a role to a level"""
        # Check if the role exists in this server
        role = discord.utils.get(ctx.guild.roles, name=role_name)
        if not role:
            await ctx.respond(f"❌ Role `{role_name}` not found in this server.")
            return

        # Insert or replace the mapping
        self.c.execute("""
            INSERT OR REPLACE INTO level_roles (guild_id, level, role_name)
            VALUES (?, ?, ?)
        """, (ctx.guild.id, level, role_name))
        self.conn.commit()

        await ctx.respond(f"✅ Role `{role_name}` will now be assigned at level {level}.")

    OWNER_ID = 1239231420803579985

    @commands.slash_command(name="premium", description="Manage premium status (owner only)")
    async def premium(self, ctx, action: str):
        if ctx.author.id != OWNER_ID:
            await ctx.respond("❌ You are not authorized to use this command.")
            return

        action = action.lower()

        if action == "enable":
            self.c.execute(
                "INSERT OR IGNORE INTO premium_guilds (guild_id) VALUES (?)",
                (ctx.guild.id,)
            )
            self.conn.commit()
            await ctx.respond("✨ Premium enabled for this server!")

        elif action == "disable":
            self.c.execute(
                "DELETE FROM premium_guilds WHERE guild_id = ?",
                (ctx.guild.id,)
            )
            self.conn.commit()
            await ctx.respond("❌ Premium disabled for this server.")

    @commands.slash_command(name="buy", description="Get premium for this server")
    async def buy(self, ctx):
        await ctx.respond(
            "💎 **Premium Server Access**\n\n"
            "**Perks:**\n"
            "• 2x–5x XP multipliers\n"
            "• XP boost events\n"
            "• Faster leveling & better engagement\n\n"
            "💳 **Price:** $5 early supporter price (will increase later)\n\n"
            "👉 Pay here:\n"
            "https://cash.app/$LucasMurgu\n\n"
            "📩 After paying:\n"
            "DM <@1239231420803579985> with a screenshot + your server name"
        )

    @commands.slash_command(name="leaderboard", description="Shows the top 10 users in this server")
    async def leaderboard(self, ctx):
        self.c.execute(
            "SELECT user_id, xp FROM levels WHERE guild_id = ? ORDER BY xp DESC LIMIT 10",
            (ctx.guild.id,)
        )
        rows = self.c.fetchall()

        if not rows:
            await ctx.respond("No XP data yet!")
            return

        leaderboard_text = ""
        for i, (user_id, xp) in enumerate(rows, start=1):
            member = ctx.guild.get_member(user_id)
            name = member.display_name if member else f"User ID {user_id}"
            level = xp // 100
            leaderboard_text += f"**{i}. {name}** — Level {level} | {xp} XP\n"

        await ctx.respond(f"🏆 **Leaderboard for {ctx.guild.name}** 🏆\n{leaderboard_text}")

    @commands.slash_command(name="set_multiplier", description="Set custom XP multiplier (premium only)")
    @commands.has_permissions(administrator=True)
    async def set_multiplier(self, ctx, multiplier: float):
        # Check if server is premium
        self.c.execute("SELECT 1 FROM premium_guilds WHERE guild_id = ?", (ctx.guild.id,))
        if not self.c.fetchone():
            await ctx.respond("❌ This server is not premium. Upgrade to premium to use this command.")
            return

        # Clamp multiplier (1x to 5x for safety)
        if multiplier < 1 or multiplier > 5:
            await ctx.respond("❌ Multiplier must be between 1 and 5.")
            return

        # Insert or update
        self.c.execute("""
            INSERT INTO guild_settings (guild_id, xp_multiplier)
            VALUES (?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET xp_multiplier=excluded.xp_multiplier
        """, (ctx.guild.id, multiplier))
        self.conn.commit()

        await ctx.respond(f"✨ XP multiplier set to **{multiplier}x** for this server!")
    
    @commands.slash_command(name="boost", description="Start a temporary XP boost (premium only)")
    @commands.has_permissions(administrator=True)
    async def boost(self, ctx, multiplier: float, minutes: int):

        # Premium check
        self.c.execute("SELECT 1 FROM premium_guilds WHERE guild_id = ?", (ctx.guild.id,))
        if not self.c.fetchone():
            await ctx.respond("❌ This server is not premium.")
            return

        if multiplier < 1 or multiplier > 5:
            await ctx.respond("❌ Multiplier must be between 1 and 5.")
            return

        if minutes < 1 or minutes > 1440:
            await ctx.respond("❌ Duration must be between 1 and 1440 minutes.")
            return

        end_time = time.time() + (minutes * 60)

        self.c.execute("""
            INSERT INTO xp_boosts (guild_id, multiplier, end_time)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id)
            DO UPDATE SET multiplier=excluded.multiplier, end_time=excluded.end_time
        """, (ctx.guild.id, multiplier, end_time))

        self.conn.commit()

        await ctx.respond(f"🚀 **{multiplier}x XP Boost** started for {minutes} minutes!")

    @commands.slash_command(name="daily", description="Claim your daily XP reward")
    async def daily(self, ctx):
        user_id = ctx.author.id
        guild_id = ctx.guild.id
        now = time.time()

        # Check last claim
        self.c.execute("""
            SELECT last_claim FROM daily_rewards
            WHERE user_id = ? AND guild_id = ?
        """, (user_id, guild_id))

        row = self.c.fetchone()

        if row:
            last_claim = row[0]
            time_left = 86400 - (now - last_claim)

            if time_left > 0:
                hours = int(time_left // 3600)
                minutes = int((time_left % 3600) // 60)
                await ctx.respond(f"⏳ You already claimed your daily reward!\nTry again in {hours}h {minutes}m.")
                return

        # Reward amount (you can tweak this)
        reward_xp = 100

        # 🔥 Add XP to user
        self.c.execute(
            "SELECT xp FROM levels WHERE user_id = ? AND guild_id = ?",
            (user_id, guild_id)
        )
        row = self.c.fetchone()
        current_xp = row[0] if row else 0
        new_xp = current_xp + reward_xp

        self.c.execute("""
            INSERT INTO levels (user_id, guild_id, xp)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, guild_id)
            DO UPDATE SET xp = excluded.xp
        """, (user_id, guild_id, new_xp))

        streak, updated = self.update_streak(user_id, guild_id)

        if not updated:
            await ctx.respond("⏳ You already claimed today!")
            return

        # Bonus based on streak
        bonus = streak * 10
        self.c.execute("SELECT 1 FROM premium_guilds WHERE guild_id = ?", (guild_id,))
        is_premium = self.c.fetchone()

        if is_premium:
            bonus = int(bonus * 2)
        reward_xp += bonus

        # Save claim time
        self.c.execute("""
            INSERT INTO daily_rewards (user_id, guild_id, last_claim)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, guild_id)
            DO UPDATE SET last_claim = excluded.last_claim
        """, (user_id, guild_id, now))

        self.conn.commit()

        await ctx.respond(
            f"🎁 Daily Reward Claimed!\n"
            f"+{reward_xp} XP\n"
            f"🔥 Streak: {streak} days (+{bonus} bonus XP)"
        )

    @commands.Cog.listener()
    async def on_guild_join(self, guild):
        channel = guild.system_channel

        if channel is None:
            for ch in guild.text_channels:
                if ch.permissions_for(guild.me).send_messages:
                    channel = ch
                    break

        if channel is None:
            return

        embed = discord.Embed(
            title="🚀 Leveling Bot Activated!",
            description=(
                "Turn your server into an **active, competitive community** 🎮\n\n"

                "🏆 **Leveling System**\n"
                "Earn XP by chatting and climb the leaderboard\n\n"

                "🪙 **Economy & Gambling**\n"
                "Earn coins and use `/coinflip` to win big\n\n"

                "🎯 **Daily Challenges**\n"
                "Complete tasks for rewards every day\n\n"

                "🔥 **Daily Streaks**\n"
                "Come back daily for bonus rewards\n\n"

                "🎁 **Daily Rewards**\n"
                "Use `/daily` to claim free XP\n\n"

                "⚡ **Premium Features**\n"
                "• XP multipliers\n"
                "• Server-wide XP boosts\n"
                "• Increased rewards\n\n"

                "👉 Start with `/rank`, `/daily`, or `/challenge`\n"
                "💎 Use `/buy` to unlock premium"
            ),
            color=discord.Color.blue()
        )

        embed.set_footer(text="Need help? The developer can help set everything up!")

        await channel.send(embed=embed)

    def generate_challenge(self):
        challenges = [
            ("messages", random.randint(10, 30)),
            ("earn_xp", random.randint(100, 300)),
            ("gamble", random.randint(1, 5))
        ]
        return random.choice(challenges)

    def get_or_create_challenge(self, user_id, guild_id):
        now = time.time()

        self.c.execute("""
            SELECT challenge_type, target, progress, last_reset, completed
            FROM daily_challenges
            WHERE user_id = ? AND guild_id = ?
        """, (user_id, guild_id))

        row = self.c.fetchone()

        if row:
            challenge_type, target, progress, last_reset, completed = row

            # Reset after 24h
            if now - last_reset > 86400:
                challenge_type, target = self.generate_challenge()
                progress = 0
                completed = 0

                self.c.execute("""
                    UPDATE daily_challenges
                    SET challenge_type=?, target=?, progress=?, last_reset=?, completed=0
                    WHERE user_id=? AND guild_id=?
                """, (challenge_type, target, 0, now, user_id, guild_id))
                self.conn.commit()

            return challenge_type, target, progress, completed

        else:
            challenge_type, target = self.generate_challenge()

            self.c.execute("""
                INSERT INTO daily_challenges
                (user_id, guild_id, challenge_type, target, progress, last_reset, completed)
                VALUES (?, ?, ?, ?, 0, ?, 0)
            """, (user_id, guild_id, challenge_type, target, now))

            self.conn.commit()

            return challenge_type, target, 0, 0
        
    def update_streak(self, user_id, guild_id):
        now = time.time()

        self.c.execute("""
            SELECT streak, last_claim FROM streaks
            WHERE user_id = ? AND guild_id = ?
        """, (user_id, guild_id))

        row = self.c.fetchone()

        if row:
            streak, last_claim = row
            time_diff = now - last_claim

            if time_diff < 86400:
                return streak, False  # already claimed today

            elif time_diff < 172800:
                streak += 1  # within 2 days → continue streak

            else:
                streak = 1  # missed day → reset

            self.c.execute("""
                UPDATE streaks
                SET streak = ?, last_claim = ?
                WHERE user_id = ? AND guild_id = ?
            """, (streak, now, user_id, guild_id))

        else:
            streak = 1
            self.c.execute("""
                INSERT INTO streaks (user_id, guild_id, streak, last_claim)
                VALUES (?, ?, ?, ?)
            """, (user_id, guild_id, streak, now))

        self.conn.commit()
        return streak, True

def setup(bot):
    bot.add_cog(Leveling(bot))