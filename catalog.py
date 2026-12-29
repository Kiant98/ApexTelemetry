"""Metric families shared by the HOI4 observer, the desktop and other tools."""
PRODUCTION=dict(infantry='步兵装备',support='支援装备',armor='装甲装备',artillery='火炮',anti_air='防空炮',
 anti_tank='反坦克炮',motorized='摩托化装备',mechanized='机械化装备',train='火车',railway_gun='列车炮',
 amphibious='两栖装备',rocket='火箭',missile='导弹',fighter='战斗机',heavy_fighter='重型战斗机',
 cas='近距支援机',naval_bomber='海军轰炸机',tactical_bomber='战术轰炸机',strategic_bomber='战略轰炸机',
 air_transport='运输机',convoy='运输船',submarine='潜艇',capital_ship='主力舰',carrier='航母',screen_ship='屏卫舰',
 ballistic_missile='弹道导弹',emplacement_gun_ammo='阵地炮弹药',flame='喷火装备',floating_harbor='浮动港口',
 interceptor='截击机',land_cruiser='陆地巡洋舰',maritime_patrol_plane='海上巡逻机',missile_launcher='导弹发射器',
 nuclear_missile='核导弹',sam_missile='防空导弹',scout_plane='侦察机',suicide='自杀式装备',support_ship='支援舰')
MODS={
 '工业与科研':dict(industrial_capacity_factory='工厂产出',industrial_capacity_dockyard='船坞产出',
    production_factory_efficiency_gain_factor='生产效率增长',production_factory_max_efficiency_factor='生产效率上限',
    production_factory_start_efficiency_factor='生产基础效率',line_change_production_efficiency_factor='转产效率保留',
    production_lack_of_resource_penalty_factor='资源不足惩罚',production_speed_buildings_factor='建造速度',
    repair_speed_factor='修复速度',research_speed_factor='科研速度',consumer_goods_factor='消费品工厂系数',
    global_building_slots_factor='建筑槽位',equipment_conversion_speed='装备改装速度',fuel_gain_factor='燃油获取',
    factory_energy_consumption='工厂能耗'),
 '政治与动员':dict(conscription='适役人口比例',conscription_factor='适役人口系数',political_power_factor='政治点获取',
    stability_factor='稳定度',war_support_factor='战争支持度',mobilization_speed='动员速度'),
 '陆军':dict(army_attack_factor='陆军攻击',army_defence_factor='陆军防御',army_org_factor='陆军组织度',
    army_morale_factor='组织度恢复',army_speed_factor='陆军速度',supply_consumption_factor='补给消耗',
    training_time_factor='训练耗时',land_reinforce_rate='增援率',dig_in_speed_factor='堑壕速度',
    planning_speed='计划速度',max_planning_factor='计划上限',breakthrough_factor='突破',
    experience_gain_army_factor='陆军经验获取',army_strength_factor='陆军生命值',equipment_capture_factor='装备缴获'),
 '空军':dict(air_attack_factor='空中攻击',air_defence_factor='空中防御',air_agility_factor='机动性',
    air_range_factor='航程',air_mission_efficiency='空军任务效率',air_superiority_efficiency='制空任务效率'),
 '海军':dict(naval_damage_factor='海军伤害',naval_defense_factor='海军防御',naval_coordination='海军协同',
    naval_morale_factor='海军恢复',naval_detection='海军探测',naval_hit_chance='海军命中率')}
WAR_ACTIONS={'DECLARE':'宣战','JOIN':'建立交战关系','CAPITULATE':'投降','CONFERENCE':'和会结束'}
def augment(f):
    for key,name,token in [
        ('FOES','交战对象数量','$foes'),('MONTHS','最长战争月数','longest_war_length'),
        ('ARMY_RATIO','陆军实力比（估算）','enemies_strength_ratio'),('NAVY_RATIO','海军实力比（估算）','enemies_naval_strength_ratio'),
        ('BATTALIONS','营数量','num_battalions'),('GARRISON','驻军人力需求','garrison_manpower_need')]:
        f[key]=('战争',name,token)
    for key,name in dict(civilian_factory='民用工厂',military_factory='军用工厂',dockyard='船坞',infrastructure='基础设施',
                         refinery='炼油厂',air_base='空军基地',supply_node='补给中心',port='港口',radar='雷达',anti_air='防空设施',
                         land_fort='陆地要塞',naval_fort='海岸要塞',fuel_silo='储油罐').items():
        f['BUILT_'+key.upper()]=('建设','累计建造'+name,'total_constructed_'+key)
    for key,name in PRODUCTION.items():
        f['OUT_'+key.upper()]=('生产','累计生产'+name,'total_equipment_produced_'+key)
    for group,mods in MODS.items():
        for key,name in mods.items():
            f['MOD_'+key.upper()]=('国家加成',name+'修正','modifier@'+key)
def category(k,group,title):
    if k=='ARMY_EQUIP_RATE':return ('军事','陆军建设','装备保障')
    if k=='SAVE_ARMY_EQUIP_RATE':return ('存档','陆军建设','装备保障')
    if k in ('SAVE_ARMY_PEOPLE','SAVE_ARMY_REQUIRED','SAVE_ARMY_FULL','SAVE_ARMY_SHORTAGE','SAVE_TEMPLATES'):
        return ('存档','陆军建设','编制与人员')
    if k.startswith('MOD_'):
        return ('国家加成',next(g for g,mods in MODS.items() if k[4:].lower() in mods),title)
    if group=='装备':
        item=title[:-2]
        kind='坦克' if '坦克' in title else '航空' if '机身' in title or '运输机' in title else '火炮与导弹' if '炮' in title or '导弹' in title else '地面装备'
        return (group,kind,item)
    if group=='生产':
        sub='海军' if any(w in title for w in ('船','舰','艇','港')) else '空军' if title.endswith('机') else '地面及其他'
        return ('工业与生产','累计产量',sub)
    if group=='建设':return ('工业与生产','累计竣工','工厂' if any(v in title for v in ('工厂','船坞')) else '设施')
    if group=='工业与资源':
        return ('工业与生产','现状','资源' if '余量' in title else '工厂与基建')
    if group=='军力与目标':
        return ('军事','兵力','人力与伤亡' if k in ('LAND','AIR','NAVY','MP','MP_AV','MP_MAX','QUEUE','LOSS','DEPLOY') else '军力与经验')
    if group=='国情':return ('国家','国情','状态' if k in ('AI','MAJOR','WAR','CAP') else '政治与科研')
    if group=='燃油与运输':return ('后勤','燃油与运输','燃料' if 'FUEL' in k else '运输与补给')
    return (group,'基础数据','指标')
